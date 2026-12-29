; TSRCALL.COM - Calls INT E4h installed by TSRCHK.COM and writes AX + AH=4Dh at PSP:0200h.

bits 16
cpu 8086
org 0x0100

start:
    jmp main

times 0x0100 - ($ - $$) db 0
res_rc:     dw 0
res_e4_ax:  dw 0
res_cs:     dw 0
res_magic:  dw 0

main:
    mov ah, 0x4D
    int 0x21
    mov [res_rc], ax

    xor ax, ax
    int 0xE4
    mov [res_e4_ax], ax

    mov [res_cs], cs
    mov word [res_magic], 0xC0D5

    mov ax, 0x4C00
    int 0x21
