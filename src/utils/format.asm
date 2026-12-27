; m26dos FORMAT.COM (clean-room, 2HD FAT12 FDD + IDE FAT16 HDD logical format)
; Usage: FORMAT <drive:>
; Supports:
;   - A: / B: 2HD FAT12 floppy (INT 1Bh DA/UA 0x90/0x91)
;   - B: / C: IDE slave HDD2 (INT 1Bh AL=0x01) FAT16 partition logical format
; Protects the current drive and requires explicit Y/N confirmation.

bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    mov si, 0x0081
    xor ch, ch
    mov cl, [0x0080]
    test cl, cl
    jz .usage
.skip_sp:
    cmp byte [si], ' '
    jne .got_arg
    inc si
    dec cl
    jnz .skip_sp
    jmp .usage
.got_arg:
    mov al, [si]
    cmp al, 'a'
    jb .up_ok
    cmp al, 'z'
    ja .up_ok
    sub al, 32
.up_ok:
    cmp al, 'A'
    jb .usage
    cmp al, 'C'
    ja .usage
    cmp byte [si + 1], ':'
    jne .usage
    mov [drv_char], al
    sub al, 'A'
    mov [tgt_drv], al

    ; Protect active current drive
    mov ah, 0x19
    int 0x21
    cmp al, [tgt_drv]
    je .cur_drv

    ; A:/B: try FDD first unless C:
    cmp byte [tgt_drv], 2
    je .try_hdd2

    mov al, 0x90
    add al, [tgt_drv]
    mov [daua], al
    call probe_fdd
    jnc .fdd_ready
    cmp byte [tgt_drv], 1
    jne .not_ready
    ; On HDD boot, B: can be FD0 (0x90) or IDE slave HDD2 (0x01)
    mov byte [daua], 0x90
    call probe_fdd
    jnc .fdd_ready
.try_hdd2:
    mov byte [daua], 0x01
    call probe_hdd
    jnc .hdd_ready
    jmp .not_ready

.fdd_ready:
    mov al, [drv_char]
    mov [msg_conf_drv], al
    mov dx, msg_conf
    call confirm_yn
    jc .abort

    ; LBA 0: Write 2HD FAT12 BPB sector
    call clear_buf
    mov si, bpb_template
    mov di, sec_buf
    mov cx, bpb_template_len
    cld
    rep movsb
    mov word [sec_buf + 510], 0xAA55
    xor ax, ax
    call write_fdd_lba
    jc .wr_err

    ; LBA 1 (FAT1 sector 0) and LBA 3 (FAT2 sector 0)
    call clear_buf
    mov byte [sec_buf + 0], 0xFE
    mov byte [sec_buf + 1], 0xFF
    mov byte [sec_buf + 2], 0xFF
    mov ax, 1
    call write_fdd_lba
    jc .wr_err
    mov ax, 3
    call write_fdd_lba
    jc .wr_err

    ; LBA 2 (FAT1 sector 1) and LBA 4 (FAT2 sector 1)
    call clear_buf
    mov ax, 2
    call write_fdd_lba
    jc .wr_err
    mov ax, 4
    call write_fdd_lba
    jc .wr_err

    ; LBA 5..10 (Root directory: 6 x 1024B sectors = 192 entries)
    mov cx, 6
    mov ax, 5
.root_loop:
    push ax
    push cx
    call write_fdd_lba
    pop cx
    pop ax
    jc .wr_err
    inc ax
    loop .root_loop

    mov dx, msg_ok
    jmp .print_ok

.hdd_ready:
    ; Read geometry from BIOS work area 0000:05F2 (heads), 0000:05F4 (spt)
    push ds
    xor ax, ax
    mov ds, ax
    mov bx, [0x05F2]            ; heads
    mov si, [0x05F4]            ; spt
    pop ds
    test bx, bx
    jz .hdd_nogeom
    test si, si
    jz .hdd_nogeom
    mov [hdd_heads], bx
    mov [hdd_spt], si

    ; Read LBA 1 (PC-98 partition table) on IDE slave (AL=0x01)
    xor dx, dx
    mov cx, 1
    call read_hdd_lba
    jc .not_ready

    ; Find first active partition entry
    mov di, sec_buf
    mov cx, 16
.pt_scan:
    cmp byte [di], 0
    jne .pt_found
    cmp byte [di + 1], 0
    jne .pt_found
    add di, 32
    loop .pt_scan
    ; No partition found on HDD2: offer to create a 20MB PC-98 FAT16 partition
    mov dx, msg_mkpart
    call confirm_yn
    jc .abort
    call clear_buf
    mov word [sec_buf + 510], 0xAA55
    xor dx, dx
    xor cx, cx
    call write_hdd_lba
    jc .wr_err
    call clear_buf
    mov byte [sec_buf + 0], 0x21     ; MID (DOS)
    mov byte [sec_buf + 1], 0x81     ; SID (active)
    mov word [sec_buf + 6], 1        ; IPL cyl 1
    mov word [sec_buf + 10], 1       ; start cyl 1
    mov ax, [hdd_spt]
    dec al
    mov [sec_buf + 12], al           ; end sec
    mov ax, [hdd_heads]
    dec al
    mov [sec_buf + 13], al           ; end head
    mov word [sec_buf + 14], 602     ; end cyl (20MB on 4x17 geometry)
    mov si, part_label
    mov di, sec_buf + 16
    mov cx, 6
    cld
    rep movsb
    xor dx, dx
    mov cx, 1
    call write_hdd_lba
    jc .wr_err
    mov di, sec_buf
    jmp .pt_found

.pt_found:
    ; start LBA = (start_cyl * heads + start_head) * spt + start_sec
    mov ax, [di + 10]
    mul word [hdd_heads]
    xor ch, ch
    mov cl, [di + 9]
    add ax, cx
    adc dx, 0
    push dx
    mul word [hdd_spt]
    pop bx
    push ax
    mov ax, bx
    mul word [hdd_spt]
    pop cx
    mov bx, ax                  ; hi add
    add dx, bx
    mov ax, cx
    xor ch, ch
    mov cl, [di + 8]
    add ax, cx
    adc dx, 0
    mov [part_lo], ax
    mov [part_hi], dx

    ; end LBA = (end_cyl * heads + end_head) * spt + end_sec (inclusive)
    mov ax, [di + 14]
    mul word [hdd_heads]
    xor ch, ch
    mov cl, [di + 13]
    add ax, cx
    adc dx, 0
    push dx
    mul word [hdd_spt]
    pop bx
    push ax
    mov ax, bx
    mul word [hdd_spt]
    pop cx
    add dx, ax
    mov ax, cx
    xor ch, ch
    mov cl, [di + 12]
    add ax, cx
    adc dx, 0
    ; total_secs = end_lba - start_lba + 1 (clamp to 16-bit for simple FAT16 <=32MB)
    sub ax, [part_lo]
    sbb dx, [part_hi]
    add ax, 1
    adc dx, 0
    test dx, dx
    jnz .hdd_big
    cmp ax, 64
    jb .hdd_nopart
    mov [part_secs], ax
    jmp .hdd_got_sz
.hdd_big:
    ; >32MB partition: clamp BPB total32 or format with 4 sec/cluster
    mov word [part_secs], 0xFFFF
.hdd_got_sz:
    ; Compute FAT16 sectors/FAT for spc=1 (<=32MB) or spc=4
    mov byte [hdd_spc], 1
    mov ax, [part_secs]
    add ax, 255
    mov cl, 8
    shr ax, cl                  ; ceil(part_secs / 256)
    test ax, ax
    jnz .spf_ok
    mov ax, 1
.spf_ok:
    mov [hdd_spf], ax

    mov al, [drv_char]
    mov [msg_hdd_drv], al
    mov dx, msg_hdd_conf
    call confirm_yn
    jc .abort

    ; Write FAT16 BPB at part_lba
    call clear_buf
    mov si, hdd_bpb_tpl
    mov di, sec_buf
    mov cx, hdd_bpb_tpl_len
    cld
    rep movsb
    mov al, [hdd_spc]
    mov [sec_buf + 0x0D], al
    mov ax, [part_secs]
    mov [sec_buf + 0x13], ax
    mov ax, [hdd_spf]
    mov [sec_buf + 0x16], ax
    mov ax, [hdd_spt]
    mov [sec_buf + 0x18], ax
    mov ax, [hdd_heads]
    mov [sec_buf + 0x1A], ax
    mov ax, [part_lo]
    mov [sec_buf + 0x1C], ax
    mov ax, [part_hi]
    mov [sec_buf + 0x1E], ax
    mov word [sec_buf + 510], 0xAA55
    mov cx, [part_lo]
    mov dx, [part_hi]
    call write_hdd_lba
    jc .wr_err

    ; Write FAT1 sector 0 and FAT2 sector 0 (F8 FF FF FF)
    call clear_buf
    mov word [sec_buf + 0], 0xFFF8
    mov word [sec_buf + 2], 0xFFFF
    mov cx, [part_lo]
    mov dx, [part_hi]
    add cx, 1
    adc dx, 0
    call write_hdd_lba
    jc .wr_err
    mov cx, [part_lo]
    mov dx, [part_hi]
    add cx, 1
    adc dx, 0
    add cx, [hdd_spf]
    adc dx, 0
    call write_hdd_lba
    jc .wr_err

    ; Zero remaining FAT1, FAT2, and root dir (32 sectors = 512 entries)
    call clear_buf
    ; FAT1[1..spf-1]
    mov ax, 1
.hf1:
    cmp ax, [hdd_spf]
    jae .hf2_init
    push ax
    mov cx, [part_lo]
    mov dx, [part_hi]
    add cx, 1
    adc dx, 0
    add cx, ax
    adc dx, 0
    call write_hdd_lba
    pop ax
    jc .wr_err
    inc ax
    jmp .hf1
.hf2_init:
    mov ax, 1
.hf2:
    cmp ax, [hdd_spf]
    jae .hr_init
    push ax
    mov cx, [part_lo]
    mov dx, [part_hi]
    add cx, 1
    adc dx, 0
    add cx, [hdd_spf]
    adc dx, 0
    add cx, ax
    adc dx, 0
    call write_hdd_lba
    pop ax
    jc .wr_err
    inc ax
    jmp .hf2
.hr_init:
    ; Root dir starts at part_lba + 1 + 2*spf, length 32 sectors (512 entries)
    mov ax, 32
    xor bx, bx
.hr:
    push ax
    push bx
    mov cx, [part_lo]
    mov dx, [part_hi]
    add cx, 1
    adc dx, 0
    add cx, [hdd_spf]
    adc dx, 0
    add cx, [hdd_spf]
    adc dx, 0
    add cx, bx
    adc dx, 0
    call write_hdd_lba
    pop bx
    pop ax
    jc .wr_err
    inc bx
    cmp bx, ax
    jb .hr

    mov dx, msg_hdd_ok
.print_ok:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

.abort:
    mov dx, msg_abort
    jmp .print_ok
.hdd_nogeom:
    mov dx, msg_nogeom
    jmp .print_err
.hdd_nopart:
    mov dx, msg_nopart
    jmp .print_err
.wr_err:
    mov dx, msg_wrerr
    jmp .print_err
.not_ready:
    mov dx, msg_nrdy
    jmp .print_err
.cur_drv:
    mov dx, msg_cur
    jmp .print_err
.usage:
    mov dx, msg_usage
.print_err:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

confirm_yn:
    mov ah, 0x09
    int 0x21
    mov ah, 0x01
    int 0x21
    push ax
    mov dx, msg_crlf
    mov ah, 0x09
    int 0x21
    pop ax
    cmp al, 'y'
    je .yes
    cmp al, 'Y'
    je .yes
    stc
    ret
.yes:
    clc
    ret

probe_fdd:
    mov al, [daua]
    mov ah, 0x56                ; MFM read
    mov ch, 3                   ; 1024B/sector
    mov cl, 0
    mov dh, 0
    mov dl, 1
    mov bx, 1024
    mov bp, sec_buf
    int 0x1B
    ret

probe_hdd:
    xor dx, dx
    xor cx, cx
    jmp read_hdd_lba

read_hdd_lba:
    mov bx, 512
    mov ax, 0x0601              ; AH=06h READ LBA, AL=01h IDE slave (HDD2)
    mov bp, sec_buf
    int 0x1B
    ret

write_hdd_lba:
    mov bx, 512
    mov ax, 0x0501              ; AH=05h WRITE LBA, AL=01h IDE slave (HDD2)
    mov bp, sec_buf
    int 0x1B
    ret

write_fdd_lba:
    push bx
    push cx
    push dx
    push bp
    xor dx, dx
    mov bx, 8
    div bx
    mov bl, dl
    inc bl
    xor dx, dx
    mov bp, 2
    div bp
    mov cl, al
    mov dh, dl
    mov dl, bl
    mov ch, 3
    mov bx, 1024
    mov al, [daua]
    mov ah, 0x55                ; MFM + Seek + WRITE (PC-98 INT 1Bh)
    mov bp, sec_buf
    int 0x1B
    pop bp
    pop dx
    pop cx
    pop bx
    ret

clear_buf:
    push ax
    push cx
    push di
    mov di, sec_buf
    mov cx, 512
    xor ax, ax
    cld
    rep stosw
    pop di
    pop cx
    pop ax
    ret

bpb_template:
    db 0xEB, 0x3C, 0x90
    db "M26DOS  "
    dw 1024
    db 1
    dw 1
    db 2
    dw 192
    dw 1232
    db 0xFE
    dw 2
    dw 8
    dw 2
    dd 0
    dd 0
    db 0x00, 0x00, 0x29
    dd 0x26122701
    db "M26DOS 2HD "
    db "FAT12   "
bpb_template_len equ $ - bpb_template

hdd_bpb_tpl:
    db 0xEB, 0x3C, 0x90
    db "M26DOS  "
    dw 512
    db 1
    dw 1
    db 2
    dw 512
    dw 0
    db 0xF8
    dw 0
    dw 17
    dw 4
    dd 0
    dd 0
    db 0x80, 0x00, 0x29
    dd 0x26122702
    db "M26DOS HDD "
    db "FAT16   "
hdd_bpb_tpl_len equ $ - hdd_bpb_tpl

msg_usage:    db "Usage: FORMAT <drive:>", 0x0D, 0x0A, "$"
msg_cur:      db "Cannot format current drive.", 0x0D, 0x0A, "$"
msg_nrdy:     db "Drive not ready.", 0x0D, 0x0A, "$"
msg_nogeom:   db "HDD geometry unavailable.", 0x0D, 0x0A, "$"
msg_nopart:   db "No active partition on HDD2.", 0x0D, 0x0A, "$"
msg_mkpart:   db "No partition on HDD2. Create 20MB FAT16 partition? (Y/N) $"
part_label:   db "MS-DOS"
msg_conf:     db "Format drive "
msg_conf_drv: db "B"
              db ": (2HD FAT12)? All data will be lost! (Y/N) $"
msg_hdd_conf: db "Format drive "
msg_hdd_drv:  db "B"
              db ": (HDD2 FAT16)? All data will be lost! (Y/N) $"
msg_crlf:     db 0x0D, 0x0A, "$"
msg_abort:    db "Format aborted.", 0x0D, 0x0A, "$"
msg_wrerr:    db "Write error (write protected or media error).", 0x0D, 0x0A, "$"
msg_ok:       db "Format complete (2HD FAT12, 192 root entries).", 0x0D, 0x0A, "$"
msg_hdd_ok:   db "Format complete (HDD2 FAT16, 512 root entries).", 0x0D, 0x0A, "$"
tgt_drv:      db 0
drv_char:     db 'B'
daua:         db 0x90
hdd_heads:    dw 0
hdd_spt:      dw 0
part_lo:      dw 0
part_hi:      dw 0
part_secs:    dw 0
hdd_spc:      db 1
hdd_spf:      dw 1
sec_buf:      times 1024 db 0
