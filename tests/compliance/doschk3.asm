; DOSCHK3.COM - SPEC-0023 LFN write/dir/truename/ext-open compliance suite
; Assemble: nasm -f bin tests/compliance/doschk3.asm -o build/DOSCHK3.COM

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

    ; --- 1: 7139h LFN MKDIR ---
    mov ax, 0x7139
    mov dx, fn_dir
    int 0x21
    jc .c1f
    call pass_case
    jmp .c2
.c1f:
    mov bl, 1
    call fail_case

.c2: ; --- 2: 713Ah LFN RMDIR (valid + missing error) ---
    mov ax, 0x713A
    mov dx, fn_dir
    int 0x21
    jc .c2f
    mov ax, 0x713A
    mov dx, fn_miss
    int 0x21
    jnc .c2f
    call pass_case
    jmp .c3
.c2f:
    mov bl, 2
    call fail_case

.c3: ; --- 3: 716Ch Extended Create New (DX=0x0010 -> CX=2) ---
    mov ax, 0x716C
    mov bx, 0x0002
    xor cx, cx
    mov dx, 0x0010
    mov si, fn_lfn1
    int 0x21
    jc .c3f
    mov [fh], ax
    cmp cx, 2
    jne .c3f
    call pass_case
    jmp .c4
.c3f:
    mov bl, 3
    call fail_case

.c4: ; --- 4: Write + Close + 716Ch Open Existing (DX=0x0001 -> CX=1) ---
    mov ah, 0x40
    mov bx, [fh]
    mov cx, 6
    mov dx, payload
    int 0x21
    jc .c4f
    mov ah, 0x3E
    mov bx, [fh]
    int 0x21
    jc .c4f
    mov ax, 0x716C
    mov bx, 0x0000
    xor cx, cx
    mov dx, 0x0001
    mov si, fn_lfn1
    int 0x21
    jc .c4f
    mov [fh], ax
    cmp cx, 1
    jne .c4f
    mov ah, 0x3F
    mov bx, [fh]
    mov cx, 6
    mov dx, rdbuf
    int 0x21
    jc .c4f
    cmp ax, 6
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

.c5: ; --- 5: 716Ch Create New on existing file (DX=0x0010 -> CF=1) ---
    mov ax, 0x716C
    mov bx, 0x0002
    xor cx, cx
    mov dx, 0x0010
    mov si, fn_lfn1
    int 0x21
    jnc .c5f
    call pass_case
    jmp .c6
.c5f:
    mov bl, 5
    call fail_case

.c6: ; --- 6: 716Ch Create/Truncate existing (DX=0x0012 -> CX=3) ---
    mov ax, 0x716C
    mov bx, 0x0002
    xor cx, cx
    mov dx, 0x0012
    mov si, fn_lfn1
    int 0x21
    jc .c6f
    cmp cx, 3
    jne .c6f
    mov bx, ax
    mov ah, 0x3E
    int 0x21
    jc .c6f
    call pass_case
    jmp .c7
.c6f:
    mov bl, 6
    call fail_case

.c7: ; --- 7: 716Ch Open Existing missing file (DX=0x0001 -> CF=1) ---
    mov ax, 0x716C
    mov bx, 0x0000
    xor cx, cx
    mov dx, 0x0001
    mov si, fn_miss
    int 0x21
    jnc .c7f
    call pass_case
    jmp .c8
.c7f:
    mov bl, 7
    call fail_case

.c8: ; --- 8: 7156h LFN RENAME ---
    mov ax, 0x7156
    mov dx, fn_lfn1
    mov di, fn_lfn2
    int 0x21
    jc .c8f
    call pass_case
    jmp .c9
.c8f:
    mov bl, 8
    call fail_case

.c9: ; --- 9: 7141h LFN UNLINK (valid + missing error) ---
    mov ax, 0x7141
    mov dx, fn_lfn2
    int 0x21
    jc .c9f
    mov ax, 0x7141
    mov dx, fn_miss
    int 0x21
    jnc .c9f
    call pass_case
    jmp .c10
.c9f:
    mov bl, 9
    call fail_case

.c10: ; --- 10: 7160h LFN TRUENAME ---
    mov ax, 0x7160
    xor cx, cx
    mov si, fn_kern
    mov di, tnbuf
    int 0x21
    jc .c10f
    cmp byte [tnbuf], 'A'
    jne .c10f
    cmp byte [tnbuf + 1], ':'
    jne .c10f
    cmp byte [tnbuf + 2], '\'
    jne .c10f
    call pass_case
    jmp .done
.c10f:
    mov bl, 10
    call fail_case

.done:
    mov dx, msg_done
    mov ah, 0x09
    int 0x21
    mov word [magic], 0xC0D3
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

fn_dir:     db "LDIR", 0
fn_lfn1:    db "LFNTEST.DAT", 0
fn_lfn2:    db "LFNREN.DAT", 0
fn_miss:    db "NO_LFN.XYZ", 0
fn_kern:    db "KERNEL.SYS", 0
payload:    db "LFN-OK"
msg_done:   db "DOSCHK3 DONE", 0x0D, 0x0A, '$'
fh:         dw 0
rdbuf:      times 16 db 0
tnbuf:      times 80 db 0
