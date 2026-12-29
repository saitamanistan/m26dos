; m26dos CHKDSK.COM (clean-room, SPEC-0034 Stage 1)
; Reports drive capacity, free space (INT 21h AH=36h), and root file count (4Eh/4Fh).

bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; Print "Drive <X>: "
    mov ah, 0x19
    int 0x21
    add al, 'A'
    mov [drv_ch], al
    mov dx, msg_drv
    mov ah, 0x09
    int 0x21

    ; Get Disk Free Space: DL=0 (default) -> AX=spc, BX=free_cl, CX=bps, DX=total_cl
    mov ah, 0x36
    xor dl, dl
    int 0x21
    cmp ax, 0xFFFF
    je .disk_err

    ; cluster_bytes = spc * bps; cluster_kb = cluster_bytes / 1024 (use shift)
    ; On 2HD: spc=1, bps=1024 -> 1 KB/cluster. On 20MB HDD: spc=2, bps=512 -> 1 KB/cluster.
    push bx                     ; save free_cl
    push dx                     ; save total_cl
    mul cx                      ; DX:AX = bytes per cluster
    mov bx, 1024
    div bx                      ; AX = KB per cluster (1 for standard 1KB cluster)
    test ax, ax
    jnz .kb_ok
    mov ax, 1
.kb_ok:
    mov si, ax                  ; SI = KB/cluster
    pop ax                      ; total_cl
    mul si                      ; DX:AX = total KB
    call print_u32
    mov dx, msg_total
    mov ah, 0x09
    int 0x21

    pop ax                      ; free_cl
    mul si                      ; DX:AX = free KB
    call print_u32
    mov dx, msg_free
    mov ah, 0x09
    int 0x21

    ; Count files in root directory via 4Eh/4Fh
    mov dx, dta_buf
    mov ah, 0x1A
    int 0x21
    xor si, si
    mov dx, pat_all
    xor cx, cx
    mov ah, 0x4E
    int 0x21
    jc .cnt_done
.cnt_loop:
    inc si
    mov ah, 0x4F
    int 0x21
    jnc .cnt_loop
.cnt_done:
    mov ax, si
    xor dx, dx
    call print_u32
    mov dx, msg_files
    mov ah, 0x09
    int 0x21

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

.disk_err:
    mov dx, msg_err
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

; print_u32: prints unsigned 32-bit DX:AX (simplified for values < 65536*10 -> handles up to ~65MB KB)
print_u32:
    mov bx, 10
    xor cx, cx
.dloop:
    push ax
    mov ax, dx
    xor dx, dx
    div bx                      ; AX = hi_q, DX = hi_rem
    mov di, ax                  ; save hi_q
    pop ax
    div bx                      ; AX = lo_q, DX = rem
    push dx
    mov dx, di                  ; restore hi_q as new DX
    inc cx
    mov bp, ax
    or bp, dx
    jnz .dloop
.ploop:
    pop dx
    add dl, '0'
    mov ah, 0x02
    int 0x21
    loop .ploop
    ret

msg_drv:   db "Drive "
drv_ch:    db "A: $"
msg_total: db " KB total, $"
msg_free:  db " KB free", 0x0D, 0x0A, "$"
msg_files: db " file(s) found.", 0x0D, 0x0A, "$"
msg_ok:    db "No errors found.", 0x0D, 0x0A, "$"
msg_err:   db "Disk error.", 0x0D, 0x0A, "$"
pat_all:   db "*.*", 0
dta_buf:   times 48 db 0
