; m26dos 2HD FD IPL (clean-room, SPEC-0002)
; Loaded by PC-98 BIOS (pc98-clean-bios) at 1FE0:0000.
; Genuine PC-98 BIOS loads only the first 512 bytes; all code+data stays <= 512B.
; Relocates stack, reads FAT12 root dir and FAT1 via INT 1Bh AH=56h,
; loads KERNEL.SYS to 0060:0000, and jumps to 0060:0000 with AL = boot_dev.

bits 16
cpu 8086
org 0x0000

KERNEL_SEG  equ 0x0060
FAT_SEG     equ 0x1000
ROOT_SEG    equ 0x1100
STACK_SEG   equ 0x1D00
STACK_PTR   equ 0x0FFE
TVRAM_CHAR  equ 0xA000

; Scratch variables live right above stack top at SS:0000.. (unused memory)
V_DEV       equ 0x00
V_N         equ 0x01
V_DATA_LBA  equ 0x02
V_LOAD_SEG  equ 0x04
V_CLUSTER   equ 0x06

start_jmp:
    jmp short ipl_start
    nop

; Reserve bytes 0x03..0x3D for the FAT12 BPB preserved by tools/build_boot.py
times 0x3E - ($ - $$) db 0

ipl_start:
    cli
    mov ax, STACK_SEG
    mov ss, ax
    mov sp, STACK_PTR
    sti
    cld

    ; Read boot device from BIOS work area 0000:0584h
    xor ax, ax
    mov ds, ax
    mov al, [0x0584]
    mov [ss:V_DEV], al

    push cs
    pop ds                      ; DS = 1FE0h (BPB + strings)

    ; Sector size code N (0=128, 1=256, 2=512, 3=1024)
    mov ax, [0x0B]              ; bytes_per_sector
    xor cl, cl
.n_loop:
    cmp ax, 128
    jbe .n_done
    shr ax, 1
    inc cl
    jmp .n_loop
.n_done:
    mov [ss:V_N], cl

    ; fat1_lba = reserved_sectors
    mov ax, [0x0E]              ; reserved_sectors
    mov cx, [0x16]              ; sectors_per_fat
    mov dx, FAT_SEG
    call read_sectors
    jc err_disk

    ; root_lba = reserved_sectors + num_fats * sectors_per_fat
    mov ax, [0x16]
    mov cl, [0x10]              ; num_fats
    xor ch, ch
    mul cx
    add ax, [0x0E]
    push ax                     ; save root_lba

    ; root_secs = (root_entries * 32 + bps - 1) / bps
    mov ax, [0x11]              ; root_entries
    mov cl, 5
    shl ax, cl
    mov bx, [0x0B]
    add ax, bx
    dec ax
    xor dx, dx
    div bx                      ; AX = root_secs
    mov cx, ax
    pop ax                      ; AX = root_lba
    push ax
    add ax, cx
    mov [ss:V_DATA_LBA], ax     ; data_lba = root_lba + root_secs
    pop ax

    mov dx, ROOT_SEG
    call read_sectors
    jc err_disk

    ; Search root directory for "KERNEL  SYS"
    mov ax, ROOT_SEG
    mov es, ax
    xor bx, bx
    mov cx, [0x11]
.find_loop:
    mov al, [es:bx]
    test al, al
    jz err_no_kernel
    cmp al, 0xE5
    je .next
    test byte [es:bx + 11], 0x18
    jnz .next

    push cx
    mov di, bx
    mov si, kernel_name
    mov cx, 11
    repe cmpsb
    pop cx
    je .found
.next:
    add bx, 32
    loop .find_loop
    jmp err_no_kernel

.found:
    mov ax, [es:bx + 26]        ; first cluster
    mov word [ss:V_LOAD_SEG], KERNEL_SEG

.load_loop:
    cmp ax, 2
    jb err_disk
    cmp ax, 0x0FF8
    jae .boot_kernel

    mov [ss:V_CLUSTER], ax
    sub ax, 2
    mov cl, [0x0D]              ; sectors_per_cluster
    xor ch, ch
    mul cx
    add ax, [ss:V_DATA_LBA]
    mov dx, [ss:V_LOAD_SEG]
    call read_sectors
    jc err_disk

    mov ax, [0x0B]
    mov cl, 4
    shr ax, cl
    mov cl, [0x0D]
    xor ch, ch
    mul cx
    add [ss:V_LOAD_SEG], ax

    ; Next cluster from FAT12 at FAT_SEG:0000
    mov ax, [ss:V_CLUSTER]
    mov bx, ax
    shr bx, 1
    add bx, ax
    mov dx, FAT_SEG
    mov es, dx
    mov dx, [es:bx]
    test ax, 1
    jz .even
    mov cl, 4
    shr dx, cl
    jmp .next_c
.even:
    and dx, 0x0FFF
.next_c:
    mov ax, dx
    jmp .load_loop

.boot_kernel:
    mov al, [ss:V_DEV]
    jmp KERNEL_SEG:0x0000

; read_sectors: AX=LBA, CX=count, DX=dest_seg (offset 0) -> CF=1 on error
read_sectors:
    push bx
    push dx
    push si
    push di
    push bp
    push es

    mov di, ax                  ; DI = LBA
    mov si, cx                  ; SI = count
    mov es, dx                  ; ES = dest_seg
.rs_loop:
    test si, si
    jz .rs_ok

    mov ax, di
    xor dx, dx
    div word [0x18]             ; spt
    mov bl, dl
    inc bl                      ; sector (1-based)
    xor dx, dx
    div word [0x1A]             ; heads
    mov cl, al                  ; cylinder
    mov dh, dl                  ; head
    mov dl, bl                  ; sector

    mov ch, [ss:V_N]
    mov bx, [0x0B]
    mov al, [ss:V_DEV]
    mov ah, 0x56                ; PC-98 INT 1Bh: MFM + Seek + READ
    xor bp, bp
    int 0x1B
    jc .rs_err

    inc di
    mov ax, [0x0B]
    mov cl, 4
    shr ax, cl
    mov bx, es
    add bx, ax
    mov es, bx
    dec si
    jmp .rs_loop

.rs_ok:
    clc
.rs_err:
    pop es
    pop bp
    pop di
    pop si
    pop dx
    pop bx
    ret

err_disk:
    mov si, msg_disk_err
    jmp print_and_halt

err_no_kernel:
    mov si, msg_no_kernel

print_and_halt:
    mov ax, TVRAM_CHAR
    mov es, ax
    xor di, di
.p_loop:
    lodsb
    test al, al
    jz .halt
    xor ah, ah
    stosw
    jmp .p_loop
.halt:
    cli
    hlt
    jmp .halt

kernel_name:   db "KERNEL  SYS"
msg_disk_err:  db "DISK ERR", 0
msg_no_kernel: db "NO KERNEL", 0

%if ($ - $$) > 512
  %error "IPL code+data exceeds 512 bytes!"
%endif

times 1024 - ($ - $$) db 0
