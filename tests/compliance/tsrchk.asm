; TSRCHK.COM - Installs INT E4h handler returning AX=0x1234 and stays resident via AH=31h.

bits 16
cpu 8086
org 0x0100

start:
    jmp install

isr_e4:
    mov ax, 0x1234
    iret

end_resident:

install:
    ; Install INT E4h -> CS:isr_e4
    mov dx, isr_e4
    mov ax, 0x25E4
    int 0x21

    ; Stay resident: 0x0040 paragraphs (1024 bytes), return code 0x05
    mov dx, 0x0040
    mov ax, 0x3105
    int 0x21
