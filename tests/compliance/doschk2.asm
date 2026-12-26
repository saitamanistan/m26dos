; DOSCHK2.COM - Extended INT 21h + PC-98 BIOS compliance suite (SPEC-0022)
; Assemble: nasm -f bin tests/compliance/doschk2.asm -o build/DOSCHK2.COM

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

    ; --- 1: 3-cluster WRITE (2500 bytes) + boundary readback ---
    mov ah, 0x3C
    xor cx, cx
    mov dx, fn_big
    int 0x21
    jc .c1f
    mov [fh], ax
    ; Fill rw_buf[0..2499] with 0x41, mark boundaries
    mov di, rw_buf
    mov cx, 2500
    mov al, 0x41
    cld
    rep stosb
    mov byte [rw_buf + 0],    0x11
    mov byte [rw_buf + 1023], 0x22
    mov byte [rw_buf + 1024], 0x33
    mov byte [rw_buf + 2047], 0x44
    mov byte [rw_buf + 2048], 0x55
    mov byte [rw_buf + 2499], 0x66
    mov ah, 0x40
    mov bx, [fh]
    mov cx, 2500
    mov dx, rw_buf
    int 0x21
    jc .c1f
    cmp ax, 2500
    jne .c1f
    call pass_case
    jmp .c2
.c1f:
    mov bl, 1
    call fail_case

.c2: ; --- 2: LSEEK CUR backward (-452 from 2500 -> 2048) + READ 1 byte (0x55) ---
    mov ax, 0x4201
    mov bx, [fh]
    mov cx, 0xFFFF
    mov dx, -452
    int 0x21
    jc .c2f
    cmp ax, 2048
    jne .c2f
    mov ah, 0x3F
    mov bx, [fh]
    mov cx, 1
    mov dx, tmp1
    int 0x21
    jc .c2f
    cmp ax, 1
    jne .c2f
    cmp byte [tmp1], 0x55
    jne .c2f
    call pass_case
    jmp .c3
.c2f:
    mov bl, 2
    call fail_case

.c3: ; --- 3: Full 2500-byte readback check across 3 clusters ---
    mov ax, 0x4200
    mov bx, [fh]
    xor cx, cx
    xor dx, dx
    int 0x21
    jc .c3f
    mov di, rd_buf
    mov cx, 2500
    xor al, al
    cld
    rep stosb
    mov ah, 0x3F
    mov bx, [fh]
    mov cx, 2500
    mov dx, rd_buf
    int 0x21
    jc .c3f
    cmp ax, 2500
    jne .c3f
    cmp byte [rd_buf + 0],    0x11
    jne .c3f
    cmp byte [rd_buf + 1023], 0x22
    jne .c3f
    cmp byte [rd_buf + 1024], 0x33
    jne .c3f
    cmp byte [rd_buf + 2047], 0x44
    jne .c3f
    cmp byte [rd_buf + 2048], 0x55
    jne .c3f
    cmp byte [rd_buf + 2499], 0x66
    jne .c3f
    call pass_case
    jmp .c4
.c3f:
    mov bl, 3
    call fail_case

.c4: ; --- 4: Mid-file overwrite does NOT shrink size_lo ---
    mov ax, 0x4200
    mov bx, [fh]
    xor cx, cx
    mov dx, 10
    int 0x21
    jc .c4f
    mov byte [tmp1], 0x77
    mov ah, 0x40
    mov bx, [fh]
    mov cx, 1
    mov dx, tmp1
    int 0x21
    jc .c4f
    mov ax, 0x4202
    mov bx, [fh]
    xor cx, cx
    xor dx, dx
    int 0x21
    jc .c4f
    cmp ax, 2500
    jne .c4f
    mov ah, 0x3E
    mov bx, [fh]
    int 0x21
    jc .c4f
    call pass_case
    jmp .c5
.c4f:
    mov bl, 4
    call fail_case

.c5: ; --- 5: AH=3Ch truncates existing non-empty file to 0 ---
    mov ah, 0x3C
    xor cx, cx
    mov dx, fn_big
    int 0x21
    jc .c5f
    mov [fh], ax
    mov ax, 0x4202
    mov bx, [fh]
    xor cx, cx
    xor dx, dx
    int 0x21
    jc .c5f
    test ax, ax
    jnz .c5f
    mov ah, 0x3E
    mov bx, [fh]
    int 0x21
    jc .c5f
    call pass_case
    jmp .c6
.c5f:
    mov bl, 5
    call fail_case

.c6: ; --- 6: AH=41h unlink BIGTEST.BIN ---
    mov ah, 0x41
    mov dx, fn_big
    int 0x21
    jc .c6f
    call pass_case
    jmp .c7
.c6f:
    mov bl, 6
    call fail_case

.c7: ; --- 7: AH=4Eh/4Fh FindFirst/FindNext wildcard *.SYS + no-match ---
    mov ah, 0x1A
    mov dx, dta_buf
    int 0x21
    mov ah, 0x4E
    mov cx, 0x37
    mov dx, wc_sys
    int 0x21
    jc .c7f
    mov ah, 0x4E
    mov cx, 0x37
    mov dx, wc_none
    int 0x21
    jnc .c7f
    call pass_case
    jmp .c8
.c7f:
    mov bl, 7
    call fail_case

.c8: ; --- 8: AX=4300h GetFileAttr existing & missing ---
    mov ax, 0x4300
    mov dx, fn_kern
    int 0x21
    jc .c8f
    test cl, 0x10           ; must not be directory
    jnz .c8f
    mov ax, 0x4300
    mov dx, fn_miss
    int 0x21
    jnc .c8f
    call pass_case
    jmp .c9
.c8f:
    mov bl, 8
    call fail_case

.c9: ; --- 9: AH=56h RENAME missing source -> CF=1 ---
    mov ah, 0x56
    mov dx, fn_miss
    mov di, fn_big
    int 0x21
    jnc .c9f
    call pass_case
    jmp .c10
.c9f:
    mov bl, 9
    call fail_case

.c10: ; --- 10: AH=39h duplicate MKDIR -> CF=1, AH=3Bh missing -> CF=1, AH=3Ah file -> CF=1 ---
    mov ah, 0x39
    mov dx, fn_dupdir
    int 0x21
    jc .c10f
    mov ah, 0x39
    mov dx, fn_dupdir
    int 0x21
    jnc .c10f
    mov ah, 0x3A
    mov dx, fn_dupdir
    int 0x21
    jc .c10f
    mov ah, 0x3B
    mov dx, fn_miss
    int 0x21
    jnc .c10f
    mov ah, 0x3A
    mov dx, fn_kern
    int 0x21
    jnc .c10f
    call pass_case
    jmp .c11
.c10f:
    mov bl, 10
    call fail_case

.c11: ; --- 11: AH=35h/25h GETVEC/SETVEC round-trip on 0xE5 ---
    mov ax, 0x35E5
    int 0x21
    push es
    push bx
    push ds
    mov ax, 0x25E5
    mov dx, 0x1234
    int 0x21
    pop ds
    mov ax, 0x35E5
    int 0x21
    cmp bx, 0x1234
    pop dx
    pop ds
    push cs
    pop ax
    mov ax, 0x25E5
    pushf
    int 0x21
    popf
    push cs
    pop ds
    jne .c11f
    call pass_case
    jmp .c12
.c11f:
    mov bl, 11
    call fail_case

.c12: ; --- 12: AH=50h/51h SETPSP/GETPSP round-trip ---
    mov ah, 0x51
    int 0x21
    mov [saved_psp], bx
    mov ah, 0x50
    mov bx, 0x1234
    int 0x21
    mov ah, 0x51
    int 0x21
    push bx
    mov ah, 0x50
    mov bx, [saved_psp]
    int 0x21
    pop bx
    cmp bx, 0x1234
    jne .c12f
    call pass_case
    jmp .c13
.c12f:
    mov bl, 12
    call fail_case

.c13: ; --- 13: AX=5801h/5800h alloc strategy 0/1/2 ---
    mov ax, 0x5801
    mov bx, 2
    int 0x21
    jc .c13f
    mov ax, 0x5800
    int 0x21
    jc .c13f
    cmp ax, 2
    jne .c13f
    mov ax, 0x5801
    xor bx, bx
    int 0x21
    jc .c13f
    call pass_case
    jmp .c14
.c13f:
    mov bl, 13
    call fail_case

.c14: ; --- 14: AH=4Ah resize PSP block (valid + FFFFh overflow) ---
    push es
    mov ax, cs
    mov es, ax
    mov ah, 0x4A
    mov bx, 0xFFFF
    int 0x21
    jnc .c14_pop_f
    cmp ax, 0x0008
    jne .c14_pop_f
    mov ah, 0x4A
    mov bx, 0x1000
    int 0x21
    jc .c14_pop_f
    pop es
    call pass_case
    jmp .c15
.c14_pop_f:
    pop es
    mov bl, 14
    call fail_case

.c15: ; --- 15: AH=2Eh/54h verify flag toggle + AX=3301h/3300h break toggle ---
    mov ax, 0x2E01
    int 0x21
    mov ah, 0x54
    int 0x21
    cmp al, 1
    jne .c15f
    mov ax, 0x2E00
    int 0x21
    mov ah, 0x54
    int 0x21
    cmp al, 0
    jne .c15f
    mov ax, 0x3301
    mov dl, 1
    int 0x21
    mov ax, 0x3300
    int 0x21
    cmp dl, 1
    jne .c15f
    mov ax, 0x3301
    mov dl, 0
    int 0x21
    call pass_case
    jmp .c16
.c15f:
    mov bl, 15
    call fail_case

.c16: ; --- 16: INT 18h cursor blink/on/off/on + WA 053Eh/053Fh ---
    mov ah, 0x12
    int 0x18
    mov ax, 0x1000
    int 0x18
    mov ah, 0x11
    int 0x18
    push es
    xor ax, ax
    mov es, ax
    mov al, [es:0x053E]
    mov ah, [es:0x053F]
    pop es
    cmp ax, 0x0101
    jne .c16f
    call pass_case
    jmp .c17
.c16f:
    mov bl, 16
    call fail_case

.c17: ; --- 17: INT 18h AH=0Bh CRT mode sense + AH=02h shift status ---
    mov ah, 0x0B
    int 0x18
    test al, al
    jz .c17f
    mov ah, 0x02
    int 0x18
    call pass_case
    jmp .c18
.c17f:
    mov bl, 17
    call fail_case

.c18: ; --- 18: INT 2Fh AX=4300h XMS installed (AL=80h) ---
    mov ax, 0x4300
    int 0x2F
    cmp al, 0x80
    jne .c18f
    call pass_case
    jmp .c19
.c18f:
    mov bl, 18
    call fail_case

.c19: ; --- 19: INT 67h EMS status/frame/version ---
    mov ah, 0x40
    int 0x67
    test ah, ah
    jnz .c19f
    mov ah, 0x41
    int 0x67
    test ah, ah
    jnz .c19f
    cmp bx, 0xD000
    jne .c19f
    mov ah, 0x46
    int 0x67
    test ah, ah
    jnz .c19f
    cmp al, 0x40
    jne .c19f
    call pass_case
    jmp .c20
.c19f:
    mov bl, 19
    call fail_case

.c20: ; --- 20: INT 28h idle + INT DCh PC-98 stub return safely ---
    int 0x28
    xor ax, ax
    mov cx, 0x000C
    int 0xDC
    call pass_case

.done:
    mov dx, msg_done
    mov ah, 0x09
    int 0x21
    mov word [magic], 0xC0D2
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

fn_big:     db "BIGTEST.BIN", 0
fn_kern:    db "KERNEL.SYS", 0
fn_miss:    db "NO_SUCH.XYZ", 0
fn_dupdir:  db "DUPDIR", 0
wc_sys:     db "*.SYS", 0
wc_none:    db "*.ZZZ", 0
msg_done:   db "DOSCHK2 DONE", 0x0D, 0x0A, '$'
fh:         dw 0
saved_psp:  dw 0
tmp1:       db 0
dta_buf:    times 64 db 0
rw_buf:     times 2504 db 0
rd_buf:     times 2504 db 0
