; m26dos MEM.COM (clean-room, SPEC-0034)
; Reports free Conventional (INT 21h 48h), XMS (INT 2Fh 4300h/4310h + AH=08h),
; and EMS (INT 67h AH=42h) memory in KB.

bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; 1) Conventional memory: INT 21h AH=48h BX=0FFFFh -> fails with BX = largest free paragraphs
    mov dx, msg_conv
    mov ah, 0x09
    int 0x21
    mov bx, 0xFFFF
    mov ah, 0x48
    int 0x21                    ; BX = free paragraphs (16B units)
    mov ax, bx
    mov cl, 6
    shr ax, cl                  ; / 64 = KB
    call print_u16
    mov dx, msg_kb
    mov ah, 0x09
    int 0x21

    ; 2) XMS extended memory: INT 2Fh AX=4300h -> AL=80h if present
    mov dx, msg_xms
    mov ah, 0x09
    int 0x21
    mov ax, 0x4300
    int 0x2F
    cmp al, 0x80
    jne .no_xms
    mov ax, 0x4310
    int 0x2F                    ; ES:BX = XMS entry
    mov [xms_off], bx
    mov [xms_seg], es
    push cs
    pop es
    mov ah, 0x08                ; Query Free Extended Memory -> AX=largest KB, DX=total free KB
    call far [xms_off]
    mov ax, dx
    call print_u16
    mov dx, msg_kb
    mov ah, 0x09
    int 0x21
    jmp .check_ems
.no_xms:
    xor ax, ax
    call print_u16
    mov dx, msg_kb
    mov ah, 0x09
    int 0x21

.check_ems:
    ; 3) EMS expanded memory: check IVT[67h] non-zero, then INT 67h AH=42h
    mov dx, msg_ems
    mov ah, 0x09
    int 0x21
    xor ax, ax
    mov es, ax
    mov ax, [es:0x67 * 4]
    or ax, [es:0x67 * 4 + 2]
    push cs
    pop es
    jz .no_ems
    mov ah, 0x42                ; Get Unallocated Page Count -> BX=free 16KB pages
    int 0x67
    test ah, ah
    jnz .no_ems
    mov ax, bx
    mov cl, 4
    shl ax, cl                  ; * 16 = KB
    call print_u16
    mov dx, msg_kb
    mov ah, 0x09
    int 0x21
    jmp .exit
.no_ems:
    xor ax, ax
    call print_u16
    mov dx, msg_kb
    mov ah, 0x09
    int 0x21

.exit:
    mov ax, 0x4C00
    int 0x21

print_u16:
    mov bx, 10
    xor cx, cx
.div:
    xor dx, dx
    div bx
    push dx
    inc cx
    test ax, ax
    jnz .div
.pr:
    pop dx
    add dl, '0'
    mov ah, 0x02
    int 0x21
    loop .pr
    ret

msg_conv: db "Conventional: $"
msg_xms:  db "Extended XMS: $"
msg_ems:  db "Expanded EMS: $"
msg_kb:   db " KB free", 0x0D, 0x0A, "$"
xms_off:  dw 0
xms_seg:  dw 0
