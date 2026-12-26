; m26dos minimal kernel (Phase 1, SPEC-0002)
; Loaded at 0060:0000 by src/boot/ipl.asm with AL = boot device code.
; Clears PC-98 text VRAM, prints the boot banner, and halts cleanly.

bits 16
org 0x0000

TVRAM_CHAR  equ 0xA000
TVRAM_ATTR  equ 0xA200
SCREEN_COLS equ 80
SCREEN_ROWS equ 25
ATTR_WHITE  equ 0x00E1

kernel_entry:
    cli
    push cs
    pop ds
    push cs
    pop es
    mov ax, 0x0800
    mov ss, ax
    mov sp, 0x0FFE
    sti
    cld

    mov [boot_dev], al

    call clear_screen

    xor ax, ax                  ; row 0
    mov si, msg_banner
    call print_line

    mov ax, 1                   ; row 1
    mov si, msg_detail
    call print_line

.halt:
    cli
    hlt
    jmp .halt

clear_screen:
    push ax
    push cx
    push di
    push es

    mov ax, TVRAM_CHAR
    mov es, ax
    xor di, di
    mov ax, 0x0020              ; ASCII space
    mov cx, SCREEN_COLS * SCREEN_ROWS
    rep stosw

    mov ax, TVRAM_ATTR
    mov es, ax
    xor di, di
    mov ax, ATTR_WHITE
    mov cx, SCREEN_COLS * SCREEN_ROWS
    rep stosw

    pop es
    pop di
    pop cx
    pop ax
    ret

; print_line:
;   AX = row (0..24)
;   DS:SI = NUL-terminated ASCII string
print_line:
    push ax
    push bx
    push di
    push es

    mov bx, SCREEN_COLS * 2
    mul bx
    mov di, ax

    mov ax, TVRAM_CHAR
    mov es, ax
.loop:
    lodsb
    test al, al
    jz .done
    xor ah, ah
    mov [es:di], ax
    add di, 2
    jmp .loop
.done:
    pop es
    pop di
    pop bx
    pop ax
    ret

boot_dev:   db 0
msg_banner: db "m26dos 0.1.0 - clean-room PC-98 DOS", 0
msg_detail: db "Booted from FD (KERNEL.SYS loaded at 0060:0000)", 0
