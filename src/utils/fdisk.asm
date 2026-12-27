; m26dos FDISK.COM (clean-room, PC-98 IDE partition manager)
; Usage: FDISK [0|1]
;   Default: unit 1 (IDE slave / HDD2, INT 1Bh AL=0x01)
;   0      : unit 0 (IDE master / HDD1, INT 1Bh AL=0x00)
; Displays, creates, or deletes the primary PC-98 FAT16 partition in LBA 1.

bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; Optional CLI arg: "0" or "1" (default 1 = HDD2)
    mov byte [unit], 1
    mov si, 0x0081
    xor ch, ch
    mov cl, [0x0080]
    test cl, cl
    jz .args_done
.sk:
    cmp byte [si], ' '
    jne .chk_arg
    inc si
    dec cl
    jnz .sk
    jmp .args_done
.chk_arg:
    cmp byte [si], '0'
    jne .chk_1
    mov byte [unit], 0
    jmp .args_done
.chk_1:
    cmp byte [si], '1'
    jne .args_done
    mov byte [unit], 1
.args_done:
    ; Read geometry from BIOS work area 0000:05F2 (heads), 0000:05F4 (spt)
    push ds
    xor ax, ax
    mov ds, ax
    mov bx, [0x05F2]
    mov si, [0x05F4]
    pop ds
    test bx, bx
    jnz .geom_ok
    mov bx, 4
.geom_ok:
    test si, si
    jnz .spt_ok
    mov si, 17
.spt_ok:
    mov [hdd_heads], bx
    mov [hdd_spt], si

    ; Probe target drive LBA 0
    xor dx, dx
    xor cx, cx
    call read_lba
    jnc .menu
    mov dx, msg_nrdy
    call print_str
    mov ax, 0x4C01
    int 0x21

.menu:
    mov al, [unit]
    add al, '1'
    mov [msg_hdr_u], al
    mov dx, msg_menu
    call print_str
    mov ah, 0x01
    int 0x21
    push ax
    mov dx, msg_crlf
    call print_str
    pop ax
    cmp al, '1'
    je .do_display
    cmp al, '2'
    je .do_create
    cmp al, '3'
    je .do_delete
    cmp al, '4'
    je .exit
    cmp al, 0x1B
    je .exit
    jmp .menu

.do_display:
    xor dx, dx
    mov cx, 1
    call read_lba
    jc .io_err
    mov di, sec_buf
    mov cx, 16
    xor bx, bx                  ; entry index 1..16
    mov byte [found_any], 0
.disp_lp:
    inc bx
    cmp byte [di], 0
    jne .disp_ent
    cmp byte [di + 1], 0
    je .disp_next
.disp_ent:
    mov byte [found_any], 1
    push cx
    push bx
    push di
    mov dx, msg_ent_pfx
    call print_str
    mov ax, bx
    call print_u16_dec
    mov dx, msg_mid
    call print_str
    mov al, [di]
    call print_hex8
    mov dx, msg_sid
    call print_str
    mov al, [di + 1]
    call print_hex8
    mov dx, msg_scyl
    call print_str
    mov ax, [di + 10]
    call print_u16_dec
    mov dx, msg_ecyl
    call print_str
    mov ax, [di + 14]
    call print_u16_dec
    mov dx, msg_lbl
    call print_str
    mov si, di
    add si, 16
    mov cx, 16
.lbl_lp:
    lodsb
    test al, al
    jz .lbl_done
    mov dl, al
    mov ah, 0x02
    int 0x21
    loop .lbl_lp
.lbl_done:
    mov dx, msg_crlf
    call print_str
    pop di
    pop bx
    pop cx
.disp_next:
    add di, 32
    loop .disp_lp
    cmp byte [found_any], 0
    jne .menu
    mov dx, msg_none
    call print_str
    jmp .menu

.do_create:
    mov dx, msg_conf_mk
    call confirm_yn
    jc .menu
    ; Ensure LBA 0 has 0xAA55 signature
    xor dx, dx
    xor cx, cx
    call read_lba
    jc .io_err
    mov word [sec_buf + 510], 0xAA55
    xor dx, dx
    xor cx, cx
    call write_lba
    jc .io_err
    ; Write primary PC-98 FAT16 partition entry at LBA 1 offset 0
    call clear_buf
    mov byte [sec_buf + 0], 0x21     ; MID (MS-DOS)
    mov byte [sec_buf + 1], 0x81     ; SID (active)
    mov word [sec_buf + 6], 1        ; IPL cyl 1
    mov word [sec_buf + 10], 1       ; start cyl 1
    mov ax, [hdd_spt]
    dec al
    mov [sec_buf + 12], al           ; end sec
    mov ax, [hdd_heads]
    dec al
    mov [sec_buf + 13], al           ; end head
    mov word [sec_buf + 14], 602     ; end cyl (20MB on 4x17)
    mov si, part_lbl
    mov di, sec_buf + 16
    mov cx, 6
    cld
    rep movsb
    xor dx, dx
    mov cx, 1
    call write_lba
    jc .io_err
    mov dx, msg_mk_ok
    call print_str
    jmp .menu

.do_delete:
    mov dx, msg_conf_del
    call confirm_yn
    jc .menu
    xor dx, dx
    mov cx, 1
    call read_lba
    jc .io_err
    mov di, sec_buf
    mov cx, 16
    xor ax, ax
    cld
    rep stosw
    xor dx, dx
    mov cx, 1
    call write_lba
    jc .io_err
    mov dx, msg_del_ok
    call print_str
    jmp .menu

.io_err:
    mov dx, msg_ioerr
    call print_str
    jmp .menu

.exit:
    mov ax, 0x4C00
    int 0x21

read_lba:
    mov al, [unit]
    mov ah, 0x06                ; PC-98 INT 1Bh: READ LBA
    mov bx, 512
    mov bp, sec_buf
    int 0x1B
    ret

write_lba:
    mov al, [unit]
    mov ah, 0x05                ; PC-98 INT 1Bh: WRITE LBA
    mov bx, 512
    mov bp, sec_buf
    int 0x1B
    ret

clear_buf:
    push ax
    push cx
    push di
    mov di, sec_buf
    mov cx, 256
    xor ax, ax
    cld
    rep stosw
    pop di
    pop cx
    pop ax
    ret

confirm_yn:
    call print_str
    mov ah, 0x01
    int 0x21
    push ax
    mov dx, msg_crlf
    call print_str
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

print_str:
    mov ah, 0x09
    int 0x21
    ret

print_hex8:
    push ax
    push cx
    push ax
    mov cl, 4
    shr al, cl
    call .nib
    pop ax
    and al, 0x0F
    call .nib
    pop cx
    pop ax
    ret
.nib:
    add al, '0'
    cmp al, '9'
    jbe .out
    add al, 7
.out:
    mov dl, al
    mov ah, 0x02
    int 0x21
    ret

print_u16_dec:
    push ax
    push bx
    push cx
    push dx
    mov bx, 10
    xor cx, cx
.div_lp:
    xor dx, dx
    div bx
    push dx
    inc cx
    test ax, ax
    jnz .div_lp
.pr_lp:
    pop dx
    add dl, '0'
    mov ah, 0x02
    int 0x21
    loop .pr_lp
    pop dx
    pop cx
    pop bx
    pop ax
    ret

unit:      db 1
found_any: db 0
hdd_heads: dw 4
hdd_spt:   dw 17
part_lbl:  db "MS-DOS"

msg_menu:
    db 0x0D, 0x0A, "m26dos FDISK - IDE HDD"
msg_hdr_u:
    db "2", 0x0D, 0x0A
    db "  1. Display partition information", 0x0D, 0x0A
    db "  2. Create FAT16 partition (20MB)", 0x0D, 0x0A
    db "  3. Delete partition #1", 0x0D, 0x0A
    db "  4. Exit", 0x0D, 0x0A
    db "Choice: $"
msg_crlf:     db 0x0D, 0x0A, "$"
msg_nrdy:     db "Target HDD not ready.", 0x0D, 0x0A, "$"
msg_ioerr:    db "Disk I/O error.", 0x0D, 0x0A, "$"
msg_none:     db "No partitions defined.", 0x0D, 0x0A, "$"
msg_ent_pfx:  db "  #$",
msg_mid:      db " MID=$"
msg_sid:      db " SID=$"
msg_scyl:     db " StartC=$"
msg_ecyl:     db " EndC=$"
msg_lbl:      db " $"
msg_conf_mk:  db "Create 20MB FAT16 partition #1 (overwrites LBA 1)? (Y/N) $"
msg_mk_ok:    db "Partition created. Run FORMAT B: (or C:) to format it.", 0x0D, 0x0A, "$"
msg_conf_del: db "Delete partition #1? (Y/N) $"
msg_del_ok:   db "Partition #1 deleted.", 0x0D, 0x0A, "$"
sec_buf:      times 512 db 0
