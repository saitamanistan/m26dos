; DOSCHK4.COM - SPEC-0026 (4301h SetAttr, 5Ah TempFile, 7143h LFN Attr)
; Assemble: nasm -f bin tests/compliance/doschk4.asm -o build/DOSCHK4.COM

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

    ; --- 1: Create ATTR.TXT, set READONLY (0x01) via 4301h, verify via 4300h ---
    mov ah, 0x3C
    xor cx, cx
    mov dx, fn_attr
    int 0x21
    jc .c1f
    mov bx, ax
    mov ah, 0x3E
    int 0x21
    jc .c1f
    mov ax, 0x4301
    mov cx, 0x0021          ; archive + readonly
    mov dx, fn_attr
    int 0x21
    jc .c1f
    mov ax, 0x4300
    mov dx, fn_attr
    int 0x21
    jc .c1f
    cmp cl, 0x21
    jne .c1f
    call pass_case
    jmp .c2
.c1f:
    mov bl, 1
    call fail_case

.c2: ; --- 2: 4301h on missing file -> CF=1 ---
    mov ax, 0x4301
    mov cx, 0x0020
    mov dx, fn_miss
    int 0x21
    jnc .c2f
    call pass_case
    jmp .c3
.c2f:
    mov bl, 2
    call fail_case

.c3: ; --- 3: 7143h BL=01h set hidden (0x22), BL=00h get back, then unlink ---
    mov ax, 0x7143
    mov bl, 0x01
    mov cx, 0x0022
    mov dx, fn_attr
    int 0x21
    jc .c3f
    mov ax, 0x7143
    mov bl, 0x00
    mov dx, fn_attr
    int 0x21
    jc .c3f
    cmp cl, 0x22
    jne .c3f
    mov ah, 0x41
    mov dx, fn_attr
    int 0x21
    jc .c3f
    call pass_case
    jmp .c4
.c3f:
    mov bl, 3
    call fail_case

.c4: ; --- 4: 5Ah Create Temporary File -> valid handle, name appended, unlinkable ---
    mov byte [tmp_path], 0  ; empty prefix -> root
    mov ah, 0x5A
    xor cx, cx
    mov dx, tmp_path
    int 0x21
    jc .c4f
    mov bx, ax
    cmp byte [tmp_path], 0
    je .c4f
    mov ah, 0x3E
    int 0x21
    jc .c4f
    mov ah, 0x41
    mov dx, tmp_path
    int 0x21
    jc .c4f
    call pass_case
    jmp .done
.c4f:
    mov bl, 4
    call fail_case

.done:
    mov dx, msg_done
    mov ah, 0x09
    int 0x21
    mov word [magic], 0xC0D4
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

fn_attr:    db "ATTR.TXT", 0
fn_miss:    db "NO_ATTR.XYZ", 0
msg_done:   db "DOSCHK4 DONE", 0x0D, 0x0A, '$'
tmp_path:   times 80 db 0
