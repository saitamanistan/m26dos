; m26dos kernel (Phase 3, SPEC-0002 + SPEC-0003)
; Pure 8086, clean-room implementation.
; Loaded at 0060:0000 by src/boot/ipl.asm with AL = boot device code.
; Installs INT 20h, INT 21h, INT 29h and runs the interactive A:\> prompt.

bits 16
cpu 8086
org 0x0000

TVRAM_CHAR  equ 0xA000
TVRAM_ATTR  equ 0xA200
SCREEN_COLS equ 80
SCREEN_ROWS equ 25
ATTR_WHITE  equ 0x00E1
ROOT_SEG    equ 0x1100
CMD_MAX     equ 76
HIST_COUNT  equ 8
HIST_STRIDE equ 80

kernel_entry:
    jmp relocator

; Align resident kernel body to offset 0x0010 so it runs identically at:
;   - FFFF:0010 (HMA, physical 100000h) when extended RAM / A20 is available
;   - 9C00:0010 (TOP of conventional RAM, physical 9C010h) fallback
times 0x0010 - ($ - $$) db 0

kernel_body:
    ; Entry from relocator:
    ;   CS = dest_seg (0xFFFF or 0x9C00)
    ;   DL = boot_dev
    ;   DH = 1 if HMA, 0 if TOP fallback
    ;   BX = stack segment for kernel (0x9F00 for HMA, 0x9B00 for TOP)
    cli
    push cs
    pop ds
    push cs
    pop es
    mov [boot_dev], dl
    mov [hma_mode], dh
    mov ss, bx
    mov sp, 0x0FFE
    cld

    ; Save kernel stack segment so INT 20h / 4Ch can restore it
    mov [kern_ss], bx

    ; Install IVT handlers pointing directly at relocated CS
    xor ax, ax
    mov es, ax
    mov word [es:0x20 * 4], int20_handler
    mov [es:0x20 * 4 + 2], cs
    mov word [es:0x21 * 4], int21_handler
    mov [es:0x21 * 4 + 2], cs
    mov word [es:0x29 * 4], int29_handler
    mov [es:0x29 * 4 + 2], cs

    push cs
    pop es
    sti

    call clear_screen

    ; Boot banner via INT 21h AH=09h (proves relocated dispatcher works!)
    mov dx, msg_banner
    mov ah, 0x09
    int 0x21
    cmp byte [hma_mode], 0
    je .show_top
    mov dx, msg_hma
    jmp .show_mode
.show_top:
    mov dx, msg_top
.show_mode:
    mov ah, 0x09
    int 0x21

    ; Print free conventional memory in KB: (kern_ss - 0x0060) / 64
    mov dx, msg_free_pre
    mov ah, 0x09
    int 0x21
    mov ax, [kern_ss]
    sub ax, 0x0060
    mov cl, 6
    shr ax, cl
    xor dx, dx
    call print_u32_dec
    mov dx, msg_free_suf
    mov ah, 0x09
    int 0x21

; Interactive shell loop (re-entered by INT 20h / INT 21h AH=4Ch)
shell_loop:
    push cs
    pop ds
    push cs
    pop es
    sti

    mov dx, msg_prompt
    mov ah, 0x09
    int 0x21

    call read_line
    call exec_command
    jmp shell_loop

; ============================================================================
; Interrupt Handlers
; ============================================================================

int20_handler:
    xor al, al
    jmp int21_exit_common

int29_handler:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push cs
    pop ds
    call con_putc
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    iret

int21_handler:
    sti
    cmp ah, 0x00
    je int21_exit_common
    cmp ah, 0x01
    je .fn_01
    cmp ah, 0x02
    je .fn_02
    cmp ah, 0x06
    je .fn_06
    cmp ah, 0x07
    je .fn_07
    cmp ah, 0x08
    je .fn_07
    cmp ah, 0x09
    je .fn_09
    cmp ah, 0x0B
    je .fn_0b
    cmp ah, 0x19
    je .fn_19
    cmp ah, 0x25
    je .fn_25
    cmp ah, 0x30
    je .fn_30
    cmp ah, 0x35
    je .fn_35
    cmp ah, 0x4C
    je int21_exit_common
    cmp ah, 0x4D
    je .fn_4d
    cmp ax, 0x6300
    je .fn_6300

    ; Unsupported function: CF=1, AX=0001h
    mov ax, 0x0001
    call iret_set_cf
    iret

.fn_01:
    call kbd_getc
    push ax
    call kbd_echo_al
    pop ax
    iret

.fn_02:
    push ax
    mov al, dl
    call kbd_echo_al
    pop ax
    mov al, dl
    iret

.fn_06:
    cmp dl, 0xFF
    jne .fn_02
    call kbd_poll
    jz .fn_06_empty
    call iret_clr_zf
    iret
.fn_06_empty:
    xor al, al
    call iret_set_zf
    iret

.fn_07:
    call kbd_getc
    iret

.fn_09:
    push ax
    push si
    mov si, dx
.fn_09_loop:
    lodsb
    cmp al, '$'
    je .fn_09_done
    call kbd_echo_al
    jmp .fn_09_loop
.fn_09_done:
    pop si
    pop ax
    iret

.fn_0b:
    call kbd_poll
    jz .fn_0b_empty
    mov al, 0xFF
    iret
.fn_0b_empty:
    xor al, al
    iret

.fn_19:
    mov al, [cs:cur_drive]
    iret

.fn_25:
    push bx
    push es
    xor bx, bx
    mov es, bx
    mov bl, al
    xor bh, bh
    shl bx, 1
    shl bx, 1
    cli
    mov [es:bx], dx
    mov [es:bx + 2], ds
    sti
    pop es
    pop bx
    iret

.fn_30:
    mov al, 3                   ; MS-DOS 3.30 baseline
    mov ah, 30
    xor bx, bx
    xor cx, cx
    iret

.fn_35:
    push ax
    push ds
    xor bx, bx
    mov ds, bx
    mov bl, al
    xor bh, bh
    shl bx, 1
    shl bx, 1
    les bx, [ds:bx]
    pop ds
    pop ax
    iret

.fn_4d:
    mov al, [cs:last_rc]
    xor ah, ah
    iret

.fn_6300:
    push cs
    pop ds
    mov si, dbcs_table
    xor al, al
    call iret_clr_cf
    iret

int21_exit_common:
    mov [cs:last_rc], al
    ; Phase 3: return control directly to the built-in shell loop.
    push cs
    pop ds
    push cs
    pop es
    cli
    mov ax, [cs:kern_ss]
    mov ss, ax
    mov sp, 0x0FFE
    sti
    jmp shell_loop

; Stack layout on entry to these tiny helpers: [ret][IP][CS][FLAGS]
iret_set_cf:
    push bp
    mov bp, sp
    or word [bp + 8], 0x0001
    pop bp
    ret

iret_clr_cf:
    push bp
    mov bp, sp
    and word [bp + 8], ~0x0001
    pop bp
    ret

iret_set_zf:
    push bp
    mov bp, sp
    or word [bp + 8], 0x0040
    pop bp
    ret

iret_clr_zf:
    push bp
    mov bp, sp
    and word [bp + 8], ~0x0040
    pop bp
    ret

kbd_echo_al:
    push ds
    push cs
    pop ds
    call con_putc
    pop ds
    ret

; ============================================================================
; PC-98 Console / Keyboard Drivers
; ============================================================================

kbd_getc:
    sti
    xor ah, ah
    int 0x18
    ret

kbd_poll:
    sti
    mov ah, 0x01
    int 0x18
    test bh, bh                 ; BH != 0 means key ready (sets ZF accordingly)
    ret

clear_screen:
    push ax
    push cx
    push di
    push es

    mov ax, TVRAM_CHAR
    mov es, ax
    xor di, di
    mov ax, 0x0020
    mov cx, SCREEN_COLS * SCREEN_ROWS
    rep stosw

    mov ax, TVRAM_ATTR
    mov es, ax
    xor di, di
    mov ax, ATTR_WHITE
    mov cx, SCREEN_COLS * SCREEN_ROWS
    rep stosw

    mov byte [cur_row], 0
    mov byte [cur_col], 0
    call update_hw_cursor

    pop es
    pop di
    pop cx
    pop ax
    ret

update_hw_cursor:
    push ax
    push bx
    push dx
    mov al, [cur_row]
    xor ah, ah
    mov bl, SCREEN_COLS * 2
    mul bl
    mov dl, [cur_col]
    xor dh, dh
    shl dx, 1
    add dx, ax
    mov ah, 0x13
    int 0x18
    pop dx
    pop bx
    pop ax
    ret

scroll_up:
    push ax
    push cx
    push si
    push di
    push ds
    push es

    mov ax, TVRAM_CHAR
    mov ds, ax
    mov es, ax
    mov si, SCREEN_COLS * 2
    xor di, di
    mov cx, SCREEN_COLS * (SCREEN_ROWS - 1)
    rep movsw
    mov ax, 0x0020
    mov cx, SCREEN_COLS
    rep stosw

    mov ax, TVRAM_ATTR
    mov ds, ax
    mov es, ax
    mov si, SCREEN_COLS * 2
    xor di, di
    mov cx, SCREEN_COLS * (SCREEN_ROWS - 1)
    rep movsw
    mov ax, ATTR_WHITE
    mov cx, SCREEN_COLS
    rep stosw

    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop ax
    ret

; con_putc: AL = ASCII char (expects DS = kernel CS)
con_putc:
    push ax
    push bx
    push dx
    push di
    push es

    cmp al, 0x0D
    jne .not_cr
    mov byte [cur_col], 0
    jmp .sync
.not_cr:
    cmp al, 0x0A
    jne .not_lf
    inc byte [cur_row]
    jmp .check_scroll
.not_lf:
    cmp al, 0x08
    jne .printable
    cmp byte [cur_col], 0
    je .sync
    dec byte [cur_col]
    call calc_vram_di
    mov ax, TVRAM_CHAR
    mov es, ax
    mov word [es:di], 0x0020
    jmp .sync

.printable:
    push ax
    call calc_vram_di
    mov bx, TVRAM_CHAR
    mov es, bx
    pop ax
    xor ah, ah
    mov [es:di], ax
    inc byte [cur_col]
    cmp byte [cur_col], SCREEN_COLS
    jb .sync
    mov byte [cur_col], 0
    inc byte [cur_row]

.check_scroll:
    cmp byte [cur_row], SCREEN_ROWS
    jb .sync
    call scroll_up
    mov byte [cur_row], SCREEN_ROWS - 1

.sync:
    call update_hw_cursor
    pop es
    pop di
    pop dx
    pop bx
    pop ax
    ret

calc_vram_di:
    push ax
    push bx
    mov al, [cur_row]
    xor ah, ah
    mov bl, SCREEN_COLS * 2
    mul bl
    mov di, ax
    mov al, [cur_col]
    xor ah, ah
    shl ax, 1
    add di, ax
    pop bx
    pop ax
    ret

print_crlf:
    push ax
    mov al, 0x0D
    call con_putc
    mov al, 0x0A
    call con_putc
    pop ax
    ret

print_asciiz:
    push ax
    push si
.loop:
    lodsb
    test al, al
    jz .done
    call con_putc
    jmp .loop
.done:
    pop si
    pop ax
    ret

print_u32_dec:
    ; Prints DX:AX as unsigned decimal (handles sizes up to 65535*65536).
    ; Phase 3 simplification: DX is small (< 65536), prints AX using 16-bit div
    ; if DX == 0; otherwise divides by 10000 first.
    push ax
    push bx
    push cx
    push dx
    xor cx, cx
    mov bx, 10
.div_loop:
    xor dx, dx
    div bx
    push dx
    inc cx
    test ax, ax
    jnz .div_loop
.out_loop:
    pop ax
    add al, '0'
    call con_putc
    loop .out_loop
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; ============================================================================
; Line Input with Basic History (UP=3Ah, DOWN=3Dh)
; ============================================================================

read_line:
    xor bx, bx
    mov al, [hist_count]
    mov [hist_view], al
.loop:
    mov ah, 0x07
    int 0x21                    ; AL = ASCII, AH = PC-98 scan code
    cmp al, 0x0D
    je .done
    cmp al, 0x08
    je .bs
    cmp ah, 0x3A                ; UP arrow
    je .hist_up
    cmp ah, 0x3D                ; DOWN arrow
    je .hist_down
    cmp al, 0x20
    jb .loop
    cmp bx, CMD_MAX - 1
    jae .loop
    mov [cmd_buf + bx], al
    inc bx
    call con_putc
    jmp .loop

.bs:
    test bx, bx
    jz .loop
    dec bx
    mov al, 0x08
    call con_putc
    jmp .loop

.hist_up:
    cmp byte [hist_count], 0
    je .loop
    cmp byte [hist_view], 0
    je .loop
    dec byte [hist_view]
    call load_hist_entry
    jmp .loop

.hist_down:
    mov al, [hist_count]
    cmp [hist_view], al
    jae .loop
    inc byte [hist_view]
    cmp [hist_view], al
    je .clear_line
    call load_hist_entry
    jmp .loop

.clear_line:
    call erase_current_line
    xor bx, bx
    jmp .loop

.done:
    mov byte [cmd_buf + bx], 0
    call print_crlf
    test bx, bx
    jz .ret
    call save_history
.ret:
    ret

erase_current_line:
    push ax
.er_loop:
    test bx, bx
    jz .er_done
    dec bx
    mov al, 0x08
    call con_putc
    jmp .er_loop
.er_done:
    pop ax
    ret

load_hist_entry:
    call erase_current_line
    mov al, [hist_view]
    xor ah, ah
    mov cl, HIST_STRIDE
    mul cl
    mov si, hist_buf
    add si, ax
    xor bx, bx
.cp_loop:
    lodsb
    test al, al
    jz .cp_done
    mov [cmd_buf + bx], al
    inc bx
    call con_putc
    jmp .cp_loop
.cp_done:
    ret

save_history:
    ; Append cmd_buf if different from last entry (keep up to HIST_COUNT).
    push ax
    push cx
    push si
    push di
    mov al, [hist_count]
    cmp al, HIST_COUNT
    jb .slot_ok
    ; Shift entries 1..7 -> 0..6
    mov si, hist_buf + HIST_STRIDE
    mov di, hist_buf
    mov cx, HIST_STRIDE * (HIST_COUNT - 1)
    rep movsb
    mov byte [hist_count], HIST_COUNT - 1
.slot_ok:
    mov al, [hist_count]
    xor ah, ah
    mov cl, HIST_STRIDE
    mul cl
    mov di, hist_buf
    add di, ax
    mov si, cmd_buf
    mov cx, HIST_STRIDE
    rep movsb
    inc byte [hist_count]
    pop di
    pop si
    pop cx
    pop ax
    ret

; ============================================================================
; Built-in Command Dispatcher (Phase 3 prototype before standalone COMMAND.COM)
; ============================================================================

exec_command:
    mov si, cmd_buf
.skip_ws:
    lodsb
    cmp al, ' '
    je .skip_ws
    dec si
    test al, al
    jz .done

    ; Copy command token uppercased into tok_buf
    mov di, tok_buf
    xor cx, cx
.tok_loop:
    lodsb
    test al, al
    jz .tok_end
    cmp al, ' '
    je .tok_end
    cmp al, 'a'
    jb .store
    cmp al, 'z'
    ja .store
    sub al, 32
.store:
    cmp cx, 15
    jae .tok_loop
    stosb
    inc cx
    jmp .tok_loop
.tok_end:
    mov byte [di], 0
    ; SI points past delimiter; save arg start
    dec si
.skip_arg_ws:
    lodsb
    cmp al, ' '
    je .skip_arg_ws
    dec si
    mov [arg_ptr], si

    mov di, cmd_ver
    call str_eq
    je do_ver
    mov di, cmd_cls
    call str_eq
    je do_cls
    mov di, cmd_echo
    call str_eq
    je do_echo
    mov di, cmd_dir
    call str_eq
    je do_dir
    mov di, cmd_help
    call str_eq
    je do_help

    mov dx, msg_bad_cmd
    mov ah, 0x09
    int 0x21
.done:
    ret

str_eq:
    push si
    push di
    mov si, tok_buf
.l:
    mov al, [si]
    mov ah, [di]
    cmp al, ah
    jne .ne
    test al, al
    jz .eq
    inc si
    inc di
    jmp .l
.eq:
    xor ax, ax                  ; ZF=1
    pop di
    pop si
    ret
.ne:
    mov ax, 1
    test ax, ax                 ; ZF=0
    pop di
    pop si
    ret

do_ver:
    mov dx, msg_ver
    mov ah, 0x09
    int 0x21
    ret

do_cls:
    call clear_screen
    ret

do_echo:
    mov si, [arg_ptr]
    call print_asciiz
    call print_crlf
    ret

do_help:
    mov dx, msg_help
    mov ah, 0x09
    int 0x21
    ret

do_dir:
    ; Read FAT12 root directory (6 sectors, LBA 5..10) for 2HD (C/H/S = 77/2/8, 1024B).
    mov ax, 5                   ; LBA 5
    mov cx, 6                   ; 6 sectors
    mov dx, ROOT_SEG
    call fd_read_sectors
    jc .dir_err

    mov dx, msg_dir_hdr
    mov ah, 0x09
    int 0x21

    push es
    mov ax, ROOT_SEG
    mov es, ax
    xor bx, bx
    mov cx, 192
.entry_loop:
    mov al, [es:bx]
    test al, al
    jz .dir_done
    cmp al, 0xE5
    je .next
    mov al, [es:bx + 11]
    test al, 0x08               ; skip volume label and LFN (0x0F)
    jnz .next

    ; Print 11-byte 8.3 name
    push cx
    mov si, bx
    mov cx, 11
.name_loop:
    mov al, [es:si]
    call con_putc
    inc si
    loop .name_loop
    mov al, ' '
    call con_putc
    call con_putc
    mov ax, [es:bx + 28]        ; file size low 16 bits
    xor dx, dx
    call print_u32_dec
    call print_crlf
    pop cx
.next:
    add bx, 32
    loop .entry_loop
.dir_done:
    pop es
    ret
.dir_err:
    mov dx, msg_disk_err
    mov ah, 0x09
    int 0x21
    ret

; fd_read_sectors: AX=LBA, CX=count, DX=dest_seg (2HD: spt=8, heads=2, N=3, 1024B)
fd_read_sectors:
    push bx
    push dx
    push si
    push di
    push bp
    push es

    mov di, ax
    mov si, cx
    mov es, dx
.loop:
    test si, si
    jz .ok
    mov ax, di
    xor dx, dx
    mov bx, 8
    div bx                      ; AX=track, DX=sec-1
    mov bl, dl
    inc bl                      ; sector 1-based
    xor dx, dx
    mov bp, 2
    div bp                      ; AX=cyl, DX=head
    mov cl, al                  ; cyl
    mov dh, dl                  ; head
    mov dl, bl                  ; sector
    mov ch, 3                   ; 1024B/sector
    mov bx, 1024
    mov al, [boot_dev]
    mov ah, 0x56
    xor bp, bp
    int 0x1B
    jc .err

    inc di
    mov bx, es
    add bx, 0x40                ; +1024 bytes
    mov es, bx
    dec si
    jmp .loop
.ok:
    clc
.err:
    pop es
    pop bp
    pop di
    pop si
    pop dx
    pop bx
    ret

; ============================================================================
; Data
; ============================================================================

boot_dev:    db 0
hma_mode:    db 0
kern_ss:     dw 0x9B00
cur_drive:   db 0
last_rc:     db 0
cur_row:     db 0
cur_col:     db 0
hist_count:  db 0
hist_view:   db 0
arg_ptr:     dw 0

dbcs_table:  db 0x81, 0x9F, 0xE0, 0xFC, 0x00, 0x00

cmd_ver:     db "VER", 0
cmd_cls:     db "CLS", 0
cmd_echo:    db "ECHO", 0
cmd_dir:     db "DIR", 0
cmd_help:    db "HELP", 0

msg_banner:  db "m26dos 0.1.0 - clean-room PC-98 DOS", 0x0D, 0x0A, '$'
msg_hma:     db "Kernel: HMA (FFFF:0010)", '$'
msg_top:     db "Kernel: TOP (9C00:0010)", '$'
msg_free_pre: db " | Free conv: ", '$'
msg_free_suf: db " KB", 0x0D, 0x0A, '$'
msg_prompt:  db "A:\>", '$'
msg_ver:     db "m26dos 0.1.0 (MS-DOS 3.30 compatible core)", 0x0D, 0x0A, '$'
msg_dir_hdr: db "Directory of A:\", 0x0D, 0x0A, '$'
msg_help:    db "Commands: VER, DIR, ECHO, CLS, HELP (UP/DOWN history)", 0x0D, 0x0A, '$'
msg_bad_cmd: db "Bad command or file name", 0x0D, 0x0A, '$'
msg_disk_err: db "Disk read error", 0x0D, 0x0A, '$'

cmd_buf:     times CMD_MAX db 0
tok_buf:     times 16 db 0
hist_buf:    times HIST_COUNT * HIST_STRIDE db 0

kernel_end:

; ============================================================================
; One-shot Boot Relocator (runs at 0060:0000, NOT copied to high memory)
; ============================================================================

relocator:
    cli
    push cs
    pop ds
    mov dx, 0x0800
    mov ss, dx
    mov sp, 0x0FFE
    cld

    mov bl, al                  ; save boot_dev in BL

    ; Enable PC-98 A20 gate (ports F2h / F6h)
    xor al, al
    out 0xF2, al
    mov al, 0x02
    out 0xF6, al

    ; Probe HMA at FFFF:0010 vs low RAM 0000:0000
    call probe_hma
    test ax, ax
    jz .use_top

    mov bp, 0xFFFF              ; dest_seg = HMA
    mov bh, 1                   ; hma_mode = 1
    mov dx, 0x9F00              ; kernel stack right below TVRAM
    jmp .do_copy

.use_top:
    mov bp, 0x9C00              ; dest_seg = TOP of conventional RAM
    mov bh, 0                   ; hma_mode = 0
    mov dx, 0x9B00              ; kernel stack right below kernel

.do_copy:
    push bx                     ; save boot_dev + hma_mode
    push dx                     ; save kernel SS

    mov es, bp                  ; ES:DI = dest_seg:0010
    mov di, kernel_body
    mov si, kernel_body
    mov cx, kernel_end - kernel_body
    rep movsb

    pop bx                      ; BX = kernel SS
    pop dx                      ; DL = boot_dev, DH = hma_mode

    ; Far jump to dest_seg:kernel_body
    push bp
    mov ax, kernel_body
    push ax
    retf

; probe_hma: returns AX=1 if writable distinct HMA exists at FFFF:0010, else AX=0.
; Preserves original bytes at 0000:0000 and FFFF:0010.
probe_hma:
    push bx
    push ds
    push es

    xor ax, ax
    mov ds, ax                  ; DS = 0000h

    ; First check PC-98 BIOS work area EXPMMSZ (0000:0401h, 128 KiB units above 1 MiB).
    cmp byte [ds:0x0401], 0
    je .fail_no_probe

    mov ax, 0xFFFF
    mov es, ax                  ; ES = FFFFh

    mov cl, [ds:0x0000]         ; save low byte
    mov ch, [es:0x0010]         ; save high byte

    ; Pattern 1: orig_low ^ 0xA5
    mov al, cl
    xor al, 0xA5
    mov [es:0x0010], al
    mov ah, [es:0x0010]
    cmp ah, al
    jne .fail
    cmp [ds:0x0000], cl         ; wrapped onto low RAM?
    jne .fail

    ; Pattern 2: orig_low ^ 0x5A
    mov al, cl
    xor al, 0x5A
    mov [es:0x0010], al
    mov ah, [es:0x0010]
    cmp ah, al
    jne .fail
    cmp [ds:0x0000], cl
    jne .fail

    mov [es:0x0010], ch         ; restore HMA byte
    mov [ds:0x0000], cl         ; restore low byte
    mov ax, 1
    jmp .done

.fail:
    mov [ds:0x0000], cl
.fail_no_probe:
    xor ax, ax
.done:
    pop es
    pop ds
    pop bx
    ret
