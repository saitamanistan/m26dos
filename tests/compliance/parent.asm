; PARENT.COM - Tests INT 21h AX=4B00h (SPEC-0024)
; Shrinks own block to 0x100 paras, tests missing file error, spawns CHILD.COM,
; verifies AH=4Dh returns 0x42, writes result at PSP:0200h (magic=0xC0D4).

bits 16
cpu 8086
org 0x0100

start:
    jmp main

times 0x0100 - ($ - $$) db 0
res_miss_cf: db 0
res_miss_ax: dw 0
res_exec_cf: db 0
res_rc:      dw 0
res_magic:   dw 0

main:
    mov word [res_magic], 0

    ; Shrink own PSP block so memory is free above parent
    push es
    mov ax, cs
    mov es, ax
    mov ah, 0x4A
    mov bx, 0x0100
    int 0x21
    pop es

    ; Fill EXEC parameter block (cmd_seg = CS)
    mov [pb_cmd_seg], cs
    mov word [pb_cmd_off], cmdline

    ; 1) Missing file -> CF=1, AX=0002h
    mov ax, 0x4B00
    mov dx, fn_miss
    push cs
    pop es
    mov bx, param_blk
    int 0x21
    mov byte [res_miss_cf], 0
    jnc .t2
    mov byte [res_miss_cf], 1
    mov [res_miss_ax], ax

.t2:
    ; 2) Launch CHILD.COM with "\x03 hi\r"
    mov ax, 0x4B00
    mov dx, fn_child
    push cs
    pop es
    mov bx, param_blk
    int 0x21
    mov byte [res_exec_cf], 0
    jnc .t2_ok
    mov byte [res_exec_cf], 1
    jmp .done
.t2_ok:
    mov ah, 0x4D
    int 0x21
    mov [res_rc], ax
    mov dx, msg_back
    mov ah, 0x09
    int 0x21

.done:
    mov word [res_magic], 0xC0D4
    mov ax, 0x4C00
    int 0x21

fn_miss:    db "NO_PROG.COM", 0
fn_child:   db "CHILD.COM", 0
cmdline:    db 3, " hi", 0x0D
msg_back:   db "PARENT-BACK", 0x0D, 0x0A, '$'
param_blk:
    dw 0                    ; env seg
pb_cmd_off: dw 0
pb_cmd_seg: dw 0
    dd 0                    ; fcb1
    dd 0                    ; fcb2
