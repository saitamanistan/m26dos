; DOSCHK5.COM - SPEC-0027 (71A6h GetFileInfoByHandle, 71A7h FileTime stub)
; Assemble: nasm -f bin tests/compliance/doschk5.asm -o build/DOSCHK5.COM

bits 16
cpu 8086
org 0x0100

start:
    jmp main

times 0x0100 - ($ - $$) db 0
pass_cnt:   dw 0
fail_cnt:   dw 0
total_cnt:  dw 0
magic:      dw 0
fail_ids:   times 64 db 0

main:
    mov word [pass_cnt], 0
    mov word [fail_cnt], 0
    mov word [total_cnt], 0
    mov word [magic], 0

    ; --- 1: 71A6h on invalid handle 99 -> CF=1, AX=06h ---
    mov ax, 0x71A6
    mov bx, 99
    mov dx, info_buf
    int 0x21
    jnc .c1f
    cmp ax, 0x0006
    jne .c1f
    call pass_case
    jmp .c2
.c1f:
    mov bl, 1
    call fail_case

.c2: ; --- 2: 71A6h on open KERNEL.SYS -> size > 0, links == 1 ---
    mov ax, 0x3D00
    mov dx, fn_kern
    int 0x21
    jc .c2f
    mov bx, ax
    push bx
    mov ax, 0x71A6
    mov dx, info_buf
    int 0x21
    pop bx
    pushf
    push ax
    mov ah, 0x3E
    int 0x21
    pop ax
    popf
    jc .c2f
    cmp word [info_buf + 0x24], 1000
    jbe .c2f
    cmp word [info_buf + 0x2C], 1
    jne .c2f
    call pass_case
    jmp .c3
.c2f:
    mov bl, 2
    call fail_case

.c3: ; --- 3: 71A7h BL=00h and BL=01h ---
    mov ax, 0x71A7
    mov bl, 0x00
    mov si, ft_buf
    int 0x21
    jc .c3f
    mov ax, 0x71A7
    mov bl, 0x01
    mov cx, 0x1234
    mov dx, 0x5678
    mov di, ft_buf
    int 0x21
    jc .c3f
    call pass_case
    jmp .done
.c3f:
    mov bl, 3
    call fail_case

.done:
    mov dx, msg_done
    mov ah, 0x09
    int 0x21
    mov word [magic], 0xC0D5
    mov ax, 0x4C00
    int 0x21

pass_case:
    inc word [pass_cnt]
    inc word [total_cnt]
    ret

fail_case:
    push bx
    push di
    mov di, [fail_cnt]
    cmp di, 64
    jae .skip_rec
    mov [fail_ids + di], bl
.skip_rec:
    inc word [fail_cnt]
    inc word [total_cnt]
    pop di
    pop bx
    ret

fn_kern:    db "KERNEL.SYS", 0
msg_done:   db "DOSCHK5 DONE", 0x0D, 0x0A, '$'
info_buf:   times 56 db 0
ft_buf:     times 16 db 0
