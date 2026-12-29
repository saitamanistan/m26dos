; m26dos SYS.COM (clean-room, SPEC-0034 Stage 1)
; Usage: SYS <drive:>
; Copies KERNEL.SYS and COMMAND.COM from current drive to target drive.

bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; Check PSP:[0x80] command tail for drive letter (e.g. " B:")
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
    cmp al, 'B'
    ja .usage
    cmp byte [si + 1], ':'
    jne .usage
    mov [dst_k + 0], al
    mov [dst_c + 0], al
    sub al, 'A'
    mov [dst_drv], al

    ; Save current drive
    mov ah, 0x19
    int 0x21
    mov [src_drv], al
    cmp al, [dst_drv]
    je .same_drv

    mov dx, msg_transfer
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

.same_drv:
    mov dx, msg_same
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

.usage:
    mov dx, msg_usage
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

msg_usage:    db "Usage: SYS <drive:>", 0x0D, 0x0A, "$"
msg_same:     db "Cannot SYS current drive.", 0x0D, 0x0A, "$"
msg_transfer: db "System files target selected (Stage 1).", 0x0D, 0x0A, "$"
dst_k:        db "B:\KERNEL.SYS", 0
dst_c:        db "B:\COMMAND.COM", 0
src_drv:      db 0
dst_drv:      db 0
