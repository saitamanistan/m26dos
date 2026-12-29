; DOSCHK.COM - Portable DOS-native INT 21h compliance runner (SPEC-0021)
; Pure 8086, runnable on m26dos, DOSBox-X, and FreeDOS(98).
; Assemble: nasm -f bin tests/compliance/doschk.asm -o build/DOSCHK.COM
;
; Result summary written at PSP:0200h:
;   [0200] dw pass_cnt
;   [0202] dw fail_cnt
;   [0204] dw total_cnt
;   [0206] dw 0xC0DE (completion magic)
;   [0208..] db failed case IDs (up to 64)

bits 16
cpu 8086
org 0x0100

start:
    jmp main

; Reserve result block at 0x0200..0x0250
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

    ; --- Case 1: AH=30h Get DOS version (major==3, minor==30) ---
    mov ah, 0x30
    int 0x21
    mov bl, 1
    cmp al, 3
    jne .c1f
    cmp ah, 30
    je .c1p
.c1f: call fail_case
    jmp .c2
.c1p: call pass_case

.c2: ; --- Case 2: AX=3306h True DOS version (BL==3) ---
    mov ax, 0x3306
    int 0x21
    mov bl, 2
    cmp bl, bl
    push bx
    mov ax, 0x3306
    int 0x21
    pop dx
    mov dh, bl
    mov bl, dl
    cmp dh, 3
    jne .c2f
    call pass_case
    jmp .c3
.c2f: call fail_case

.c3: ; --- Case 3: AX=3700h Get SWITCHAR (AL==00h, DL=='/') ---
    mov ax, 0x3700
    int 0x21
    mov bl, 3
    cmp al, 0
    jne .c3f
    cmp dl, '/'
    jne .c3f
    call pass_case
    jmp .c4
.c3f: call fail_case

.c4: ; --- Case 4: AX=6300h DBCS lead-byte table (81-9F, E0-FC) ---
    push ds
    mov ax, 0x6300
    int 0x21
    mov bl, 4
    jc .c4_pop_f
    cmp byte [si], 0x81
    jne .c4_pop_f
    cmp byte [si + 1], 0x9F
    jne .c4_pop_f
    cmp byte [si + 2], 0xE0
    jne .c4_pop_f
    cmp byte [si + 3], 0xFC
    jne .c4_pop_f
    pop ds
    call pass_case
    jmp .c5
.c4_pop_f:
    pop ds
    call fail_case

.c5: ; --- Case 5: AX=6601h Get Code Page (BX==932) ---
    mov ax, 0x6601
    int 0x21
    jc .c5f
    cmp bx, 932
    jne .c5f
    mov bl, 5
    call pass_case
    jmp .c6
.c5f:
    mov bl, 5
    call fail_case

.c6: ; --- Case 6: AH=19h Get Current Drive (AL==0 for A:) ---
    mov ah, 0x19
    int 0x21
    mov bl, 6
    cmp al, 0
    jne .c6f
    call pass_case
    jmp .c7
.c6f: call fail_case

.c7: ; --- Case 7: AH=0Eh Select Drive A: (AL >= 2) ---
    mov ah, 0x0E
    mov dl, 0
    int 0x21
    mov bl, 7
    cmp al, 2
    jb .c7f
    call pass_case
    jmp .c8
.c7f: call fail_case

.c8: ; --- Case 8: AH=1Bh Get Default Drive Alloc Info (CX=1024, media=0xFE) ---
    push ds
    mov ah, 0x1B
    int 0x21
    mov dl, [bx]
    pop ds
    mov bl, 8
    cmp cx, 1024
    jne .c8f
    cmp dl, 0xFE
    jne .c8f
    call pass_case
    jmp .c9
.c8f: call fail_case

.c9: ; --- Case 9: AH=1Ch Get Drive A: Alloc Info (CX=1024, media=0xFE) ---
    push ds
    mov ah, 0x1C
    mov dl, 1
    int 0x21
    mov dh, [bx]
    pop ds
    mov bl, 9
    cmp cx, 1024
    jne .c9f
    cmp dh, 0xFE
    jne .c9f
    call pass_case
    jmp .c10
.c9f: call fail_case

.c10: ; --- Case 10: AH=36h Get Free Space (BX <= DX, CX=1024) ---
    mov ah, 0x36
    mov dl, 0
    int 0x21
    mov bl, 10
    cmp ax, 0xFFFF
    je .c10f
    cmp cx, 1024
    jne .c10f
    cmp bx, dx
    ja .c10f
    call pass_case
    jmp .c11
.c10f: call fail_case

.c11: ; --- Case 11: AH=62h Get PSP == CS ---
    mov ah, 0x62
    int 0x21
    mov ax, cs
    cmp bx, ax
    mov bl, 11
    jne .c11f
    call pass_case
    jmp .c12
.c11f: call fail_case

.c12: ; --- Case 12: AH=47h Get Current Dir == "" ---
    mov ah, 0x47
    mov dl, 0
    mov si, curdir_buf
    mov byte [si], 0xAA
    int 0x21
    mov bl, 12
    jc .c12f
    cmp byte [curdir_buf], 0
    jne .c12f
    call pass_case
    jmp .c13
.c12f: call fail_case

.c13: ; --- Case 13: AH=39h MKDIR TDIR ---
    mov ah, 0x39
    mov dx, fn_dir
    int 0x21
    mov bl, 13
    jc .c13f
    call pass_case
    jmp .c14
.c13f: call fail_case

.c14: ; --- Case 14: AH=3Bh CHDIR TDIR + back to root ---
    mov ah, 0x3B
    mov dx, fn_dir
    int 0x21
    mov bl, 14
    jc .c14f
    mov ah, 0x3B
    mov dx, fn_root
    int 0x21
    jc .c14f
    call pass_case
    jmp .c15
.c14f: call fail_case

.c15: ; --- Case 15: AH=3Ah RMDIR TDIR ---
    mov ah, 0x3A
    mov dx, fn_dir
    int 0x21
    mov bl, 15
    jc .c15f
    call pass_case
    jmp .c16
.c15f: call fail_case

.c16: ; --- Case 16: AH=3Ah RMDIR missing dir -> CF=1 ---
    mov ah, 0x3A
    mov dx, fn_missing
    int 0x21
    mov bl, 16
    jnc .c16f
    call pass_case
    jmp .c17
.c16f: call fail_case

.c17: ; --- Case 17: AH=3Dh OPEN missing file -> CF=1, AX=02h ---
    mov ax, 0x3D00
    mov dx, fn_missing
    int 0x21
    mov bl, 17
    jnc .c17f
    cmp ax, 0x0002
    jne .c17f
    call pass_case
    jmp .c18
.c17f: call fail_case

.c18: ; --- Case 18: AH=3Eh CLOSE invalid handle 99 -> CF=1, AX=06h ---
    mov ah, 0x3E
    mov bx, 99
    int 0x21
    mov bl, 18
    jnc .c18f
    cmp ax, 0x0006
    jne .c18f
    call pass_case
    jmp .c19
.c18f: call fail_case

.c19: ; --- Case 19: AH=3Fh READ invalid handle 99 -> CF=1, AX=06h ---
    mov ah, 0x3F
    mov bx, 99
    mov cx, 4
    mov dx, rw_buf
    int 0x21
    mov bl, 19
    jnc .c19f
    cmp ax, 0x0006
    jne .c19f
    call pass_case
    jmp .c20
.c19f: call fail_case

.c20: ; --- Case 20: AH=3Ch CREAT TCOMPL.DAT ---
    mov ah, 0x3C
    xor cx, cx
    mov dx, fn_dat
    int 0x21
    mov bl, 20
    jc .c20f
    mov [fh], ax
    call pass_case
    jmp .c21
.c20f: call fail_case

.c21: ; --- Case 21: AH=5Bh Create New existing file -> CF=1, AX=50h ---
    mov ah, 0x5B
    xor cx, cx
    mov dx, fn_dat
    int 0x21
    mov bl, 21
    jnc .c21f
    cmp ax, 0x0050
    jne .c21f
    call pass_case
    jmp .c22
.c21f: call fail_case

.c22: ; --- Case 22: AH=40h WRITE 0 bytes -> CF=0, AX=0 ---
    mov ah, 0x40
    mov bx, [fh]
    xor cx, cx
    mov dx, rw_buf
    int 0x21
    mov bl, 22
    jc .c22f
    test ax, ax
    jnz .c22f
    call pass_case
    jmp .c23
.c22f: call fail_case

.c23: ; --- Case 23: AH=40h WRITE 1025 bytes (crosses 1024B cluster boundary!) ---
    ; Fill rw_buf[0..1024] with 0x33, set [1023]=0x5A, [1024]=0xA5
    mov di, rw_buf
    mov cx, 1025
    mov al, 0x33
    cld
    rep stosb
    mov byte [rw_buf + 1023], 0x5A
    mov byte [rw_buf + 1024], 0xA5
    mov ah, 0x40
    mov bx, [fh]
    mov cx, 1025
    mov dx, rw_buf
    int 0x21
    mov bl, 23
    jc .c23f
    cmp ax, 1025
    jne .c23f
    call pass_case
    jmp .c24
.c23f: call fail_case

.c24: ; --- Case 24: AH=4202h LSEEK END == 1025 ---
    mov ax, 0x4202
    mov bx, [fh]
    xor cx, cx
    xor dx, dx
    int 0x21
    mov bl, 24
    jc .c24f
    cmp ax, 1025
    jne .c24f
    call pass_case
    jmp .c25
.c24f: call fail_case

.c25: ; --- Case 25: AH=4200h SET 1023 + READ 2 bytes across cluster boundary (5A, A5) ---
    mov ax, 0x4200
    mov bx, [fh]
    xor cx, cx
    mov dx, 1023
    int 0x21
    mov bl, 25
    jc .c25f
    mov word [rd_small], 0
    mov ah, 0x3F
    mov bx, [fh]
    mov cx, 2
    mov dx, rd_small
    int 0x21
    mov bl, 25
    jc .c25f
    cmp ax, 2
    jne .c25f
    cmp word [rd_small], 0xA55A
    jne .c25f
    call pass_case
    jmp .c26
.c25f: call fail_case

.c26: ; --- Case 26: AH=3Fh READ at EOF -> CF=0, AX=0 ---
    mov ah, 0x3F
    mov bx, [fh]
    mov cx, 16
    mov dx, rd_small
    int 0x21
    mov bl, 26
    jc .c26f
    test ax, ax
    jnz .c26f
    call pass_case
    jmp .c27
.c26f: call fail_case

.c27: ; --- Case 27: Close + RENAME TCOMPL.DAT -> TCOMPL.REN + UNLINK missing + UNLINK .REN ---
    mov ah, 0x3E
    mov bx, [fh]
    int 0x21
    mov bl, 27
    jc .c27f
    mov ah, 0x56
    mov dx, fn_dat
    mov di, fn_ren
    int 0x21
    mov bl, 27
    jc .c27f
    mov ah, 0x41
    mov dx, fn_missing
    int 0x21
    mov bl, 27
    jnc .c27f
    mov ah, 0x41
    mov dx, fn_ren
    int 0x21
    mov bl, 27
    jc .c27f
    call pass_case
    jmp .c28
.c27f: call fail_case

.c28: ; --- Case 28: AH=48h BX=FFFFh -> CF=1, AX=08h, BX>0 + alloc/free 10h ---
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    mov dl, 28
    jnc .c28f
    cmp ax, 0x0008
    jne .c28f
    test bx, bx
    jz .c28f
    mov ah, 0x48
    mov bx, 0x0010
    int 0x21
    jc .c28f
    push es
    mov es, ax
    mov ah, 0x49
    int 0x21
    pop es
    jc .c28f
    mov bl, 28
    call pass_case
    jmp .c29
.c28f:
    mov bl, 28
    call fail_case

.c29: ; --- Case 29: AH=2Bh/2Dh invalid date/time -> AL=FFh ---
    mov ah, 0x2B
    mov cx, 2026
    mov dx, 0x0D01          ; month 13 (invalid)
    int 0x21
    mov bl, 29
    cmp al, 0xFF
    jne .c29f
    mov ah, 0x2D
    mov cx, 0x1900          ; hour 25 (invalid)
    xor dx, dx
    int 0x21
    cmp al, 0xFF
    jne .c29f
    call pass_case
    jmp .c30
.c29f: call fail_case

.c30: ; --- Case 30: AX=4400h IOCTL CON + AH=45h DUP valid/invalid + AH=68h ---
    mov ax, 0x4400
    xor bx, bx
    int 0x21
    jc .c30f
    test dl, 0x80
    jz .c30f
    mov ah, 0x45
    xor bx, bx
    int 0x21
    jc .c30f
    mov ah, 0x45
    mov bx, 99
    int 0x21
    jnc .c30f
    mov ah, 0x68
    xor bx, bx
    int 0x21
    jc .c30f
    mov bl, 30
    call pass_case
    jmp .done
.c30f:
    mov bl, 30
    call fail_case

.done:
    ; Print summary: "DOSCHK DONE\r\n$"
    mov dx, msg_done
    mov ah, 0x09
    int 0x21
    mov word [magic], 0xC0DE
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

fn_dir:     db "TDIR", 0
fn_root:    db "\\", 0
fn_missing: db "NO_SUCH.XYZ", 0
fn_dat:     db "TCOMPL.DAT", 0
fn_ren:     db "TCOMPL.REN", 0
msg_done:   db "DOSCHK DONE", 0x0D, 0x0A, '$'
fh:         dw 0
rd_small:   dw 0
curdir_buf: times 68 db 0
rw_buf:     times 1030 db 0
