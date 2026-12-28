; m26dos PC-98 IDE HDD IPL (clean-room, SPEC-0030)
; Loaded by pc98-clean-bios ide_boot_body() (LBA 0 + LBA 1 = 1024B) at 1FC0:0000.
; Signature "IPL1" at offset +4..+7; LBA 1 (0x200..0x3FF) holds the PC-98 partition table.
; Loads KERNEL.SYS from first active FAT16 partition (<= 32MB, 512B/sec) to 0060:0000,
; then jumps with AL=0x80, BX=0x4844 ("HD"), DX=part_lba, CX=0.

bits 16
cpu 8086
org 0x0000

KERNEL_SEG  equ 0x0060
BPB_SEG     equ 0x1000
FAT_SEC_SEG equ 0x1100
ROOT_SEG    equ 0x1200
STACK_SEG   equ 0x1E00
STACK_PTR   equ 0x0FFE
TVRAM_CHAR  equ 0xA000

; Stack-relative vars at BP+off (SS=1E00h, BP=0F00h)
V_PART      equ 0x00            ; word: part_lba (16-bit, up to 32MB)
V_FAT       equ 0x02            ; word: fat1_lba
V_DATA      equ 0x04            ; word: data_lba
V_ROOT_ENT  equ 0x06            ; word: root_entries
V_SPC       equ 0x08            ; word: sectors_per_cluster
V_LOAD_SEG  equ 0x0A            ; word: current load segment
V_CL        equ 0x0C            ; word: current cluster
V_CFS       equ 0x0E            ; word: cached FAT sector offset

    jmp short start
    nop
    db 0
    db "IPL1"

start:
    cli
    mov ax, STACK_SEG
    mov ss, ax
    mov sp, STACK_PTR
    mov bp, 0x0F00
    sti
    cld
    mov word [bp+V_CFS], 0xFFFF

    ; Geometry from BIOS work area: 0000:05F2 (H), 0000:05F4 (S)
    xor ax, ax
    mov ds, ax
    mov bx, [0x05F2]            ; heads
    mov si, [0x05F4]            ; spt

    ; First active partition entry at 1FC0:0200
    push cs
    pop ds
    mov di, 0x0200
    mov cx, 16
.pt:
    test byte [di], 0x7F
    jnz .pt_ok
    add di, 32
    loop .pt
    jmp err_hd
.pt_ok:
    ; part_lba = (cyl * heads + head) * spt + sec
    mov ax, [di+10]
    mul bx
    xor ch, ch
    mov cl, [di+9]
    add ax, cx
    mul si
    mov cl, [di+8]
    add ax, cx
    mov [bp+V_PART], ax

    ; Read BPB (1 sector) to BPB_SEG:0000
    mov cx, 1
    mov dx, BPB_SEG
    call rd
    jc err_hd

    mov ax, BPB_SEG
    mov ds, ax
    xor ah, ah
    mov al, [0x0D]
    mov [bp+V_SPC], ax
    mov ax, [0x11]
    mov [bp+V_ROOT_ENT], ax

    ; fat_lba = part_lba + reserved
    mov ax, [bp+V_PART]
    add ax, [0x0E]
    mov [bp+V_FAT], ax

    ; root_lba = fat_lba + num_fats * spf
    mov ax, [0x16]
    xor ch, ch
    mov cl, [0x10]
    mul cx
    add ax, [bp+V_FAT]
    mov di, ax                  ; DI = root_lba

    ; root_secs = (root_ent * 32 + 511) >> 9
    mov ax, [bp+V_ROOT_ENT]
    mov cl, 5
    shl ax, cl
    add ax, 511
    mov cl, 9
    shr ax, cl
    mov cx, ax                  ; CX = root_secs
    add ax, di
    mov [bp+V_DATA], ax

    ; Read root dir to ROOT_SEG:0000
    mov ax, di
    mov dx, ROOT_SEG
    call rd
    jc err_hd

    ; Search for "KERNEL  SYS"
    push cs
    pop ds
    mov ax, ROOT_SEG
    mov es, ax
    xor bx, bx
    mov cx, [bp+V_ROOT_ENT]
.find:
    cmp byte [es:bx], 0
    je err_nk
    test byte [es:bx+11], 0x18
    jnz .fnext
    push cx
    mov di, bx
    mov si, kname
    mov cx, 11
    repe cmpsb
    pop cx
    je found_k
.fnext:
    add bx, 32
    loop .find
err_nk:
err_hd:
    push cs
    pop ds
    mov ax, TVRAM_CHAR
    mov es, ax
    xor di, di
    mov si, msg_err
.p: lodsb
    test al, al
    jz .h
    xor ah, ah
    stosw
    jmp .p
.h: cli
    hlt
    jmp .h

found_k:
    mov ax, [es:bx+26]
    mov word [bp+V_LOAD_SEG], KERNEL_SEG
.ld:
    cmp ax, 2
    jb err_hd
    cmp ax, 0xFFF8
    jae .go
    mov [bp+V_CL], ax
    sub ax, 2
    mov cx, [bp+V_SPC]
    mul cx
    add ax, [bp+V_DATA]
    mov dx, [bp+V_LOAD_SEG]
    call rd
    jc err_hd
    mov ax, [bp+V_SPC]
    mov cl, 5
    shl ax, cl
    add [bp+V_LOAD_SEG], ax

    ; FAT16 next cluster (single-sector cached)
    mov bx, [bp+V_CL]
    mov cl, 8
    shr bx, cl
    cmp bx, [bp+V_CFS]
    je .fhit
    mov ax, [bp+V_FAT]
    add ax, bx
    mov cx, 1
    mov dx, FAT_SEC_SEG
    call rd
    jc err_hd
    mov [bp+V_CFS], bx
.fhit:
    mov bx, [bp+V_CL]
    and bx, 0x00FF
    shl bx, 1
    mov ax, FAT_SEC_SEG
    mov es, ax
    mov ax, [es:bx]
    jmp .ld

.go:
    mov dx, [bp+V_PART]
    xor cx, cx
    mov bx, 0x4844
    mov al, 0x80
    jmp KERNEL_SEG:0x0000

; rd: AX = 16-bit LBA, CX = sector count (512B), DX = dest_seg
rd:
    push bx
    push si
    push di
    push bp
    push es
    mov di, ax
    mov si, cx
    mov es, dx
.rl:
    test si, si
    jz .rok
    mov cx, di
    xor dx, dx
    mov bx, 512
    mov ax, 0x0600
    xor bp, bp
    int 0x1B
    jc .rerr
    inc di
    mov ax, es
    add ax, 0x20
    mov es, ax
    dec si
    jmp .rl
.rok:
    clc
.rerr:
    pop es
    pop bp
    pop di
    pop si
    pop bx
    ret

kname:   db "KERNEL  SYS"
msg_err: db "HD ERR", 0

%if ($ - $$) > 512
  %error "HD IPL code+data exceeds 512 bytes!"
%endif

times 512 - ($ - $$) db 0
