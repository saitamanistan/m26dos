; CHILD.COM - Child program launched by PARENT.COM via INT 21h AX=4B00h
; Checks PSP:[0x80] == "\x03 hi\r", prints "CHILD-OK\r\n", exits with code 0x42.

bits 16
cpu 8086
org 0x0100

start:
    cmp byte [0x0080], 3
    jne .bad
    cmp byte [0x0081], ' '
    jne .bad
    cmp byte [0x0082], 'h'
    jne .bad
    cmp byte [0x0083], 'i'
    jne .bad
    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C42          ; exit code 0x42
    int 0x21
.bad:
    mov ax, 0x4C99
    int 0x21

msg_ok: db "CHILD-OK", 0x0D, 0x0A, '$'
