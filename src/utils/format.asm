; m26dos FORMAT.COM (clean-room, SPEC-0034 Stage 1)
; Usage: FORMAT <drive:>
; Protects the current boot drive from accidental wipe; reports drive readiness.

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
    cmp al, 'B'
    ja .usage
    cmp byte [si + 1], ':'
    jne .usage
    sub al, 'A'
    mov [tgt_drv], al

    ; Protect active current drive
    mov ah, 0x19
    int 0x21
    cmp al, [tgt_drv]
    je .cur_drv

    ; Probe target drive readiness via PC-98 INT 1Bh AH=06h (read LBA 0)
    mov al, 0x90
    add al, [tgt_drv]
    mov ah, 0x56
    mov ch, 3
    mov cl, 0
    mov dx, 0x0001
    mov bx, 1024
    mov bp, sec_buf
    int 0x1B
    jc .not_ready

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

.not_ready:
    mov dx, msg_nrdy
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

.cur_drv:
    mov dx, msg_cur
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

msg_usage: db "Usage: FORMAT <drive:>", 0x0D, 0x0A, "$"
msg_cur:   db "Cannot format current drive.", 0x0D, 0x0A, "$"
msg_nrdy:  db "Drive not ready.", 0x0D, 0x0A, "$"
msg_ok:    db "Drive ready (Stage 1 format guard).", 0x0D, 0x0A, "$"
tgt_drv:   db 0
sec_buf:   times 1024 db 0
