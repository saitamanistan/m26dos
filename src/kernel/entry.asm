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
FAT_SEG     equ 0x9800
ROOT_SEG    equ 0x9880
TMP_SEG     equ 0x9A00
ENV_SEG     equ 0x0060          ; 256-byte DOS environment segment (0060:0000..00FF)
PSP_SEG     equ 0x0080
CMD_MAX     equ 76
HIST_COUNT  equ 8
HIST_STRIDE equ 80
FTAB_SLOTS  equ 16
FTAB_MAX_HDL equ (4 + FTAB_SLOTS)
FTAB_BYTES  equ (FTAB_SLOTS * 12)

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
    ; In TOP mode (hma_mode == 0), cap MCB allocations below 9000:0000
    test dh, dh
    jnz .mcb_lim_ok
    mov word [mcb_limit_seg], 0x9000
.mcb_lim_ok:
    ; Initialize DOS sentinel 'M' MCB at PSP_SEG - 2 (SPEC-0041: [SYSVARS-2] -> 007Eh)
    ; so MCB chain walks work even when launched via COMMAND.COM / .COM (not just try_exec_exe).
    mov ax, PSP_SEG - 2
    mov bl, 0x4D                ; 'M'
    mov cx, 0x0008              ; owner = DOS system
    xor dx, dx                  ; size = 0 -> next MCB is PSP_SEG - 1
    call mcb_write_hdr

    ; Install IVT handlers pointing directly at relocated CS
    xor ax, ax
    mov es, ax
    ; Clear stale boot-time relocator bytes in PC-98 IO.SYS CON work area (0000:0700..07DF)
    ; and populate default row/attribute fields (SPEC-0006 §4; fixes FILMTN 0xC7 yellow attrs).
    mov di, 0x0700
    mov cx, 0x00E0 / 2
    rep stosw
    mov byte [es:0x0712], SCREEN_ROWS - 1
    mov byte [es:0x0714], ATTR_WHITE
    mov byte [es:0x071D], ATTR_WHITE
    mov word [es:0x20 * 4], int20_handler
    mov [es:0x20 * 4 + 2], cs
    mov word [es:0x21 * 4], int21_handler
    mov [es:0x21 * 4 + 2], cs
    mov word [es:0x22 * 4], int20_handler
    mov [es:0x22 * 4 + 2], cs
    mov word [es:0x23 * 4], int23_handler
    mov [es:0x23 * 4 + 2], cs
    mov word [es:0x24 * 4], int24_handler
    mov [es:0x24 * 4 + 2], cs
    mov word [es:0x25 * 4], int25_handler
    mov [es:0x25 * 4 + 2], cs
    mov word [es:0x26 * 4], int26_handler
    mov [es:0x26 * 4 + 2], cs
    mov word [es:0x27 * 4], int27_handler
    mov [es:0x27 * 4 + 2], cs
    mov word [es:0x28 * 4], int28_handler
    mov [es:0x28 * 4 + 2], cs
    mov word [es:0x29 * 4], int29_handler
    mov [es:0x29 * 4 + 2], cs
    mov word [es:0x2F * 4], int2f_handler
    mov [es:0x2F * 4 + 2], cs
    mov word [es:0x33 * 4], int33_handler
    mov [es:0x33 * 4 + 2], cs
    mov word [es:0xDC * 4], intdc_handler
    mov [es:0xDC * 4 + 2], cs

    ; Initialize PC-98 DOS CON work area (0000:0711h..071Ch) safely below PSP_SEG=0080h
    mov byte [es:0x0711], 0x01  ; function key line visible (PC-98 default)
    mov byte [es:0x0712], 0x18  ; 25 rows - 1 (24)
    mov byte [es:0x071C], 0xE1  ; default white text attribute

    ; Place minimal PC-98 IO.SYS-compatible CON device header at 0060:0120 (phys 0720h)
    ; below PSP_SEG=0080h so drivers scanning 0060:0000 for "CON" (next_seg=0060h) succeed.
    mov word [es:0x0720], 0x0138 ; next_off
    mov word [es:0x0722], 0x0060 ; next_seg (0060h)
    mov word [es:0x0724], 0x8013 ; attr: char | stdin | stdout | special
    mov word [es:0x0726], 0x014A ; strategy offset (0060:014A -> retf)
    mov word [es:0x0728], 0x014B ; interrupt offset (0060:014B -> retf)
    mov word [es:0x072A], 0x4F43 ; "CO"
    mov word [es:0x072C], 0x204E ; "N "
    mov word [es:0x072E], 0x2020 ; "  "
    mov word [es:0x0730], 0x2020 ; "  "
    mov word [es:0x0738], 0xFFFF ; dummy next header terminator
    mov word [es:0x073A], 0xFFFF
    mov word [es:0x073C], 0x0000
    mov word [es:0x073E], 0x014A
    mov word [es:0x0740], 0x014B
    mov byte [es:0x074A], 0xCB   ; retf (strategy stub)
    mov byte [es:0x074B], 0xCB   ; retf (interrupt stub)

    push cs
    pop es
    sti

    ; Wire SYSVARS+00h -> dpb_a -> dpb_b, DPB+12h -> blk_dev_hdr, NUL -> clk_dev_hdr -> blk_dev_hdr
    mov word [sysvars_tbl], dpb_a
    mov [sysvars_tbl + 2], cs
    mov word [sysvars_tbl + 0x22], clk_dev_hdr
    mov [sysvars_tbl + 0x24], cs
    mov word [clk_dev_hdr], blk_dev_hdr
    mov [clk_dev_hdr + 2], cs
    mov word [dpb_a + 0x12], blk_dev_hdr
    mov [dpb_a + 0x14], cs
    mov word [dpb_a + 0x19], dpb_b
    mov [dpb_a + 0x1B], cs
    mov word [dpb_b + 0x12], blk_dev_hdr
    mov [dpb_b + 0x14], cs

    ; Clear screen before CONFIG.SYS so DEVICE= driver banners remain visible
    call clear_screen

    ; Initialize HDD BPB geometry when booted from IDE .hdi (SPEC-0030)
    call init_hdd_bpb

    ; Parse CONFIG.SYS before banner / shell loop
    call process_config_sys

    ; Install built-in EMS 4.0 driver (INT 67h) unless EMS=OFF
    call ems_init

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

    ; Print free conventional memory in KB: (kern_ss - PSP_SEG) / 64
    mov dx, msg_free_pre
    mov ah, 0x09
    int 0x21
    mov ax, [kern_ss]
    cmp ax, [mcb_limit_seg]
    jbe .free_have_top
    mov ax, [mcb_limit_seg]
.free_have_top:
    sub ax, PSP_SEG
    mov cl, 6
    shr ax, cl
    xor dx, dx
    call print_u32_dec
    mov dx, msg_free_suf
    mov ah, 0x09
    int 0x21

    ; Execute AUTOEXEC.BAT if present before interactive prompt
    call process_autoexec_bat

    ; If CONFIG.SYS specified SHELL=COMMAND.COM, launch standalone COMMAND.COM
    cmp byte [cfg_shell_com], 1
    jne shell_loop
    mov si, fname_command_com
    mov di, cmd_buf
    mov cx, 8
    rep movsb
    call exec_command

; Interactive shell loop (re-entered by INT 20h / INT 21h AH=4Ch)
shell_loop:
    push cs
    pop ds
    push cs
    pop es
    sti
    call init_hw_cursor

    call print_prompt

    call read_line
    call exec_command
    jmp shell_loop

; ============================================================================
; Interrupt Handlers
; ============================================================================

int20_handler:
    xor al, al
    jmp int21_exit_common

int27_handler:
    ; INT 27h: Terminate and Stay Resident (DX = resident bytes from CS)
    add dx, 15
    mov cl, 4
    shr dx, cl
    xor al, al
    jmp int21_tsr_common

int28_handler:
    ; DOS idle interrupt (called by TSRs / VZ filer while polling keyboard)
    iret

int33_handler:
    ; Built-in PC-98 bus mouse INT 33h driver (ports 7FD9h/7FDDh/7FDFh, m26dos#96)
    ; Can be disabled via CONFIG.SYS MOUSE=OFF (cfg_mouse = 0).
    cmp byte [cs:cfg_mouse], 0
    jne .m_enabled
    cmp ax, 0x0000
    je .m_disabled_rst
    cmp ax, 0x0021
    je .m_disabled_rst
    iret
.m_disabled_rst:
    xor ax, ax
    xor bx, bx
    iret
.m_enabled:
    cmp ax, 0x0000
    je .m_reset
    cmp ax, 0x0021
    je .m_reset
    cmp ax, 0x0001
    je .m_show
    cmp ax, 0x0002
    je .m_hide
    cmp ax, 0x0003
    je .m_status
    cmp ax, 0x0004
    je .m_setpos
    cmp ax, 0x0005
    je .m_btn_info
    cmp ax, 0x0006
    je .m_btn_info
    cmp ax, 0x0007
    je .m_set_xrange
    cmp ax, 0x0008
    je .m_set_yrange
    cmp ax, 0x0009
    je .m_set_gcursor
    cmp ax, 0x000B
    je .m_motion
    cmp ax, 0x000F
    je .m_iret
    cmp ax, 0x000C
    je .m_set_cb
    cmp ax, 0x0014
    je .m_xchg_cb
    cmp ax, 0x0015
    je .m_state_sz
    iret

.m_reset:
    call mouse_cursor_hide
    push dx
    mov dx, 0x7FDF
    mov al, 0x93                ; PC-98 bus mouse 8255 mode: A/B/CL input, CH output
    out dx, al
    mov dx, 0x7FDD
    mov al, 0x10                ; release latch, mask IRQ
    out dx, al
    pop dx
    mov word [cs:ms_x], 320
    mov word [cs:ms_y], 200
    mov word [cs:ms_min_x], 0
    mov word [cs:ms_max_x], 639
    mov word [cs:ms_min_y], 0
    mov word [cs:ms_max_y], 399
    mov word [cs:ms_dx], 0
    mov word [cs:ms_dy], 0
    mov word [cs:ms_btn], 0
    mov word [cs:ms_vis], 0
    mov word [cs:ms_drawn], 0
    mov word [cs:ms_custom_cur], 0
    mov word [cs:ms_hot_x], 0
    mov word [cs:ms_hot_y], 0
    mov word [cs:ms_cb_mask], 0
    mov word [cs:ms_cb_off], 0
    mov word [cs:ms_cb_seg], 0
    mov ax, 0xFFFF              ; mouse driver installed
    mov bx, 2                   ; 2-button mouse
    iret

.m_show:
    mov word [cs:ms_vis], 1
    call mouse_cursor_sync
    iret

.m_hide:
    mov word [cs:ms_vis], 0
    call mouse_cursor_hide
    iret

.m_status:
    call mouse_poll_hw
    call mouse_cursor_sync
    mov bx, [cs:ms_btn]
    mov cx, [cs:ms_x]
    mov dx, [cs:ms_y]
    iret

.m_setpos:
    mov [cs:ms_x], cx
    mov [cs:ms_y], dx
    call mouse_clamp
    call mouse_cursor_sync
    iret

.m_btn_info:
    call mouse_poll_hw
    call mouse_cursor_sync
    mov ax, [cs:ms_btn]
    xor bx, bx
    mov cx, [cs:ms_x]
    mov dx, [cs:ms_y]
    iret

.m_set_xrange:
    cmp cx, dx
    jle .mx_ok
    xchg cx, dx
.mx_ok:
    mov [cs:ms_min_x], cx
    mov [cs:ms_max_x], dx
    call mouse_clamp
    call mouse_cursor_sync
    iret

.m_set_yrange:
    cmp cx, dx
    jle .my_ok
    xchg cx, dx
.my_ok:
    mov [cs:ms_min_y], cx
    mov [cs:ms_max_y], dx
    call mouse_clamp
    call mouse_cursor_sync
    iret

.m_set_gcursor:
    ; AX=0009h: BX=hot X, CX=hot Y, ES:DX=32 words (16 AND mask + 16 XOR mask)
    call mouse_cursor_hide
    push ax
    push cx
    push si
    push di
    push ds
    push es
    mov [cs:ms_hot_x], bx
    mov [cs:ms_hot_y], cx
    push es
    pop ds                      ; DS:SI = caller ES:DX + 32 (XOR mask)
    mov si, dx
    add si, 32
    push cs
    pop es
    mov di, ms_cur_xor
    mov cx, 16
    rep movsw
    mov word [cs:ms_custom_cur], 1
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop ax
    call mouse_cursor_sync
    iret

.m_set_cb:
    ; AX=000Ch: CX=event mask, ES:DX=far callback
    mov [cs:ms_cb_mask], cx
    mov [cs:ms_cb_off], dx
    mov [cs:ms_cb_seg], es
    iret

.m_xchg_cb:
    ; AX=0014h: exchange callback; returns old CX=mask, ES:DX=far ptr
    push ax
    mov ax, [cs:ms_cb_mask]
    mov [cs:ms_cb_mask], cx
    mov cx, ax
    mov ax, [cs:ms_cb_off]
    mov [cs:ms_cb_off], dx
    mov dx, ax
    mov ax, [cs:ms_cb_seg]
    mov [cs:ms_cb_seg], es
    mov es, ax
    pop ax
    iret

.m_motion:
    call mouse_poll_hw
    mov cx, [cs:ms_dx]
    mov dx, [cs:ms_dy]
    mov word [cs:ms_dx], 0
    mov word [cs:ms_dy], 0
    iret

.m_state_sz:
    xor bx, bx
    iret

.m_iret:
    iret

; Poll PC-98 bus mouse hardware (7FD9h/7FDDh/7FDFh) and update ms_x/ms_y/ms_btn/ms_dx/ms_dy
mouse_poll_hw:
    push ax
    push bx
    push cx
    push dx

    ; Ensure 8255 mode is initialized (port A input)
    mov dx, 0x7FDF
    mov al, 0x93
    out dx, al

    ; Latch counters (HC=1, SXY=0, SHL=0) and read X low + buttons
    mov dx, 0x7FDD
    mov al, 0x90
    out dx, al
    mov dx, 0x7FD9
    in al, dx
    mov bl, al
    and bl, 0x0F                ; X lo
    ; Active-low buttons in high nibble: bit 7 = Left, bit 5 = Right
    xor cx, cx
    test al, 0x80
    jnz .no_l
    or cx, 1
.no_l:
    test al, 0x20
    jnz .no_r
    or cx, 2
.no_r:
    mov [cs:ms_btn], cx

    ; X hi (SHL=1)
    mov dx, 0x7FDD
    mov al, 0xB0
    out dx, al
    mov dx, 0x7FD9
    in al, dx
    and al, 0x0F
    shl al, 1
    shl al, 1
    shl al, 1
    shl al, 1
    or bl, al                   ; BL = signed 8-bit dX

    ; Y lo (SXY=1, SHL=0)
    mov dx, 0x7FDD
    mov al, 0xD0
    out dx, al
    mov dx, 0x7FD9
    in al, dx
    mov bh, al
    and bh, 0x0F

    ; Y hi (SXY=1, SHL=1)
    mov dx, 0x7FDD
    mov al, 0xF0
    out dx, al
    mov dx, 0x7FD9
    in al, dx
    and al, 0x0F
    shl al, 1
    shl al, 1
    shl al, 1
    shl al, 1
    or bh, al                   ; BH = signed 8-bit dY

    ; Release latch (HC=0) so hardware clears delta counters
    mov dx, 0x7FDD
    mov al, 0x10
    out dx, al

    mov al, bl
    cbw
    add [cs:ms_dx], ax
    add [cs:ms_x], ax
    mov al, bh
    cbw
    add [cs:ms_dy], ax
    add [cs:ms_y], ax
    call mouse_clamp

    pop dx
    pop cx
    pop bx
    pop ax
    ret

mouse_clamp:
    push ax
    mov ax, [cs:ms_x]
    cmp ax, [cs:ms_min_x]
    jge .mc_xhi
    mov ax, [cs:ms_min_x]
.mc_xhi:
    cmp ax, [cs:ms_max_x]
    jle .mc_xst
    mov ax, [cs:ms_max_x]
.mc_xst:
    mov [cs:ms_x], ax
    mov ax, [cs:ms_y]
    cmp ax, [cs:ms_min_y]
    jge .mc_yhi
    mov ax, [cs:ms_min_y]
.mc_yhi:
    cmp ax, [cs:ms_max_y]
    jle .mc_yst
    mov ax, [cs:ms_max_y]
.mc_yst:
    mov [cs:ms_y], ax
    pop ax
    ret

ms_x:       dw 320
ms_y:       dw 200
ms_min_x:   dw 0
ms_max_x:   dw 639
ms_min_y:   dw 0
ms_max_y:   dw 399
ms_dx:      dw 0
ms_dy:      dw 0
ms_btn:     dw 0
ms_vis:     dw 0
ms_drawn:      dw 0
ms_drawn_x:    dw 0
ms_drawn_y:    dw 0
ms_custom_cur: dw 0
ms_hot_x:      dw 0
ms_hot_y:      dw 0
ms_cb_mask:    dw 0
ms_cb_off:     dw 0
ms_cb_seg:     dw 0
ms_cur_xor:    times 16 dw 0

; 8x10 white arrow cursor bitmap (MSB = leftmost pixel)
ms_arrow_bmp:
    db 0x80, 0xC0, 0xE0, 0xF0, 0xF8, 0xFC, 0xF0, 0xD8, 0x0C, 0x0C

mouse_cursor_hide:
    cmp word [cs:ms_drawn], 0
    je .mch_done
    push ax
    push bx
    mov ax, [cs:ms_drawn_x]
    mov bx, [cs:ms_drawn_y]
    call mouse_xor_cursor
    mov word [cs:ms_drawn], 0
    pop bx
    pop ax
.mch_done:
    ret

mouse_cursor_sync:
    cmp word [cs:ms_vis], 0
    je mouse_cursor_hide
    push ax
    push bx
    mov ax, [cs:ms_x]
    mov bx, [cs:ms_y]
    cmp word [cs:ms_drawn], 0
    je .mcs_draw
    cmp ax, [cs:ms_drawn_x]
    jne .mcs_move
    cmp bx, [cs:ms_drawn_y]
    je .mcs_done
.mcs_move:
    call mouse_cursor_hide
.mcs_draw:
    mov ax, [cs:ms_x]
    mov bx, [cs:ms_y]
    mov [cs:ms_drawn_x], ax
    mov [cs:ms_drawn_y], bx
    call mouse_xor_cursor
    mov word [cs:ms_drawn], 1
.mcs_done:
    pop bx
    pop ax
    ret

; mouse_xor_cursor: XOR arrow (8x10) or custom 16x16 cursor onto B/R/G GVRAM at (AX=x, BX=y).
mouse_xor_cursor:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push es

    ; Apply hotspot offset when using custom cursor
    cmp word [cs:ms_custom_cur], 0
    je .mxc_no_hot
    sub ax, [cs:ms_hot_x]
    sub bx, [cs:ms_hot_y]
    cmp ax, 0
    jge .mxc_hx_ok
    xor ax, ax
.mxc_hx_ok:
    cmp bx, 0
    jge .mxc_hy_ok
    xor bx, bx
.mxc_hy_ok:
.mxc_no_hot:
    ; Compute row byte offset: di = y * 80 + (x >> 3)
    push ax
    mov ax, bx
    mov cx, 80
    mul cx
    mov di, ax
    pop ax
    mov cx, ax
    shr ax, 1
    shr ax, 1
    shr ax, 1
    add di, ax                  ; DI = base byte offset
    and cx, 7                   ; CL = bit shift right (0..7)
    mov [cs:ms_shift_tmp], cl
    mov [cs:ms_col_tmp], ax     ; byte column (0..79)
    mov [cs:ms_row_tmp], bx     ; starting y

    ; XOR 3 planes: 0xA800 (B), 0xB000 (R), 0xB800 (G)
    mov dx, 0xA800
.mxc_plane:
    mov es, dx
    push di
    push bx
    mov bx, [cs:ms_row_tmp]
    cmp word [cs:ms_custom_cur], 0
    jne .mxc_custom_plane
    mov si, ms_arrow_bmp
    mov ch, 10                  ; 10 rows
.mxc_row:
    cmp bx, 400
    jae .mxc_plane_done
    mov al, [cs:si]
    xor ah, ah
    mov cl, [cs:ms_shift_tmp]
    push bx
    mov bl, al
    xor bh, bh
    xchg bh, bl                 ; BX = pat << 8
    shr bx, cl
    xor [es:di], bh
    cmp word [cs:ms_col_tmp], 79
    jae .mxc_no_spill
    xor [es:di + 1], bl
.mxc_no_spill:
    pop bx
    inc si
    add di, 80
    inc bx
    dec ch
    jnz .mxc_row
    jmp .mxc_plane_done
.mxc_custom_plane:
    mov si, ms_cur_xor
    mov ch, 16                  ; 16 rows
.mxc_crow:
    cmp bx, 400
    jae .mxc_plane_done
    push bx
    push dx
    mov ax, [cs:si]             ; 16-bit big-endian pattern word (MSB left)
    xor dx, dx                  ; AX:DX = 24-bit shifted mask
    mov cl, [cs:ms_shift_tmp]
    test cl, cl
    jz .mxc_c_nosh
.mxc_c_sh:
    shr ax, 1
    rcr dx, 1
    dec cl
    jnz .mxc_c_sh
.mxc_c_nosh:
    xor [es:di], ah
    cmp word [cs:ms_col_tmp], 79
    jae .mxc_c_done
    xor [es:di + 1], al
    cmp word [cs:ms_col_tmp], 78
    jae .mxc_c_done
    xor [es:di + 2], dh
.mxc_c_done:
    pop dx
    pop bx
    add si, 2
    add di, 80
    inc bx
    dec ch
    jnz .mxc_crow
.mxc_plane_done:
    pop bx
    pop di
    add dx, 0x0800
    cmp dx, 0xC000
    jb .mxc_plane

    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

ms_shift_tmp: db 0
ms_col_tmp:   dw 0
ms_row_tmp:   dw 0

; Write 16-byte MCB header at AX:0000: BL=sig ('M'/'Z'), CX=owner, DX=size (paras)
mcb_write_hdr:
    push es
    push di
    mov es, ax
    xor di, di
    mov [es:0x00], bl
    mov [es:0x01], cx
    mov [es:0x03], dx
    mov word [es:0x05], 0
    mov word [es:0x07], 0
    mov word [es:0x09], 0
    mov word [es:0x0B], 0
    mov word [es:0x0D], 0
    pop di
    pop es
    ret

; Maintain trailing free 'Z' MCB at mcb_next_seg (when < mcb_limit_seg)
mcb_sync_tail:
    push ax
    push bx
    push cx
    push dx
    mov ax, [cs:mcb_next_seg]
    mov dx, [cs:mcb_limit_seg]
    cmp ax, dx
    jae .mst_done
    sub dx, ax
    dec dx
    mov bl, 0x5A                ; 'Z'
    xor cx, cx                  ; owner = 0 (free)
    call mcb_write_hdr
.mst_done:
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; Write MCB header for cur_psp at (cur_psp - 1) and trailing free 'Z' MCB at mcb_next_seg
mcb_sync_psp_and_tail:
    push ax
    push bx
    push cx
    push dx
    mov cx, [cs:cur_psp]
    test cx, cx
    jz .mspt_tail
    mov ax, cx
    dec ax
    mov dx, [cs:mcb_next_seg]
    sub dx, cx
    mov bl, 0x4D                ; 'M'
    mov cx, [cs:mcb_next_seg]
    cmp cx, [cs:mcb_limit_seg]
    jb .mspt_sig_ok
    mov bl, 0x5A                ; 'Z'
.mspt_sig_ok:
    mov cx, [cs:cur_psp]
    call mcb_write_hdr
.mspt_tail:
    call mcb_sync_tail
    pop dx
    pop cx
    pop bx
    pop ax
    ret

int23_handler:
    ; Default Ctrl+C / Ctrl+Break handler (SPEC-0035)
    iret

int24_handler:
    ; Default Critical Error handler: AL=03h (Fail) (SPEC-0035)
    mov al, 0x03
    iret

; int25_handler / int26_handler: Absolute Disk Read / Write (SPEC-0035)
; Input: AL=drive (0=A:, 1=B:), CX=count, DX=start LBA, DS:BX=caller buffer
; Contract: leaves original FLAGS word on caller stack (caller does popf / add sp, 2)
int25_handler:
    push ax
    xor ah, ah                  ; 0 = READ
    jmp int25_26_common

int26_handler:
    push ax
    mov ah, 1                   ; 1 = WRITE

int25_26_common:
    ; Stack at entry here: [saved AX][IP][CS][FLAGS]
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    sti

    mov si, ax                  ; SI lo = drive, SI hi = 0(read)/1(write)
    push cs
    pop ds
    mov al, [cur_drive]
    push ax                     ; save cur_drive
    mov ax, si
    cmp al, 1
    ja .abs_err
    mov [cur_drive], al

    ; Bounce one sector at a time through TMP_SEG:0000 for arbitrary DS:BX offset
    ; Recover caller DS:BX from stack
    mov bp, sp
    ; Stack: [saved cur_drv][es][ds][bp][di][si][dx][cx][bx][ax][ip][cs][flags]
    mov di, bx                  ; caller offset
    mov es, [bp + 4]            ; caller DS
    ; CX = count, DX = start LBA
    mov ax, dx                  ; AX = LBA
.abs_loop:
    test cx, cx
    jz .abs_ok
    mov word [cs:tmp_cache_cl], 0
    push ax
    push cx
    mov dx, TMP_SEG
    mov cx, 1
    mov bx, si
    test bh, bh
    jnz .abs_write
    call fd_read_sectors
    jc .abs_pop_err
    ; Copy 1024B (or 512B on HDD) from TMP_SEG:0000 -> caller ES:DI
    push ds
    push es
    push si
    push di
    mov ax, TMP_SEG
    mov ds, ax
    xor si, si
    mov cx, 512
    call is_cur_hdd
    jne .cp_rd
    mov cx, 256
.cp_rd:
    cld
    rep movsw
    pop di
    pop si
    pop es
    pop ds
    jmp .abs_adv
.abs_write:
    ; Copy 1024B (or 512B on HDD) from caller ES:DI -> TMP_SEG:0000
    push ds
    push es
    push si
    push di
    push es
    pop ds
    mov si, di
    mov ax, TMP_SEG
    mov es, ax
    xor di, di
    mov cx, 512
    call is_cur_hdd
    jne .cp_wr
    mov cx, 256
.cp_wr:
    cld
    rep movsw
    pop di
    pop si
    pop es
    pop ds
    call fd_write_sectors
    jc .abs_pop_err
.abs_adv:
    pop cx
    pop ax
    inc ax
    add di, 1024
    call is_cur_hdd
    jne .adv_ok
    sub di, 512
.adv_ok:
    dec cx
    jmp .abs_loop
.abs_pop_err:
    pop cx
    pop ax
.abs_err:
    pop ax
    mov [cur_drive], al
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    mov ax, 0x0207
    stc
    retf
.abs_ok:
    pop ax
    mov [cur_drive], al
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    clc
    retf

intdc_handler:
    ; PC-98 DOS INT DCh function/editing key table (SPEC-0029, m26dos#89)
    ; CL=0Ch: copy fnkey_tbl entry/table -> DS:DX (get)
    ; CL=0Dh: copy DS:DX -> fnkey_tbl entry/table (set)
    ;   AX=0000h: full 386-byte table
    ;   AX=0001h..0014h (1..20): F1..F10 / Shift+F1..F10 (16 bytes each)
    ;   AX=0015h..001Fh (21..31): editing/arrow keys E0..E10 (6 bytes each)
    ;   AX>001Fh: safe no-op
    cmp cl, 0x0C
    je .get_tbl
    cmp cl, 0x0D
    je .set_tbl
    cmp cl, 0x12
    je .get_ext_flag
    cmp cl, 0x13
    je .get_drv_tbl
    iret
.get_ext_flag:
    ; CL=12h: indicate INT DCh CL=13h extended drive-table query is supported
    ; (setup_98.exe checks AX != 0; otherwise falls back to reading [0060:25D2]
    ;  with DS=0x0060, which overflows memory with CX=65536 on HMA kernels).
    mov ax, 0x0001
    iret
.get_drv_tbl:
    ; CL=13h: fill PC-98 drive table at DS:DX (27-byte header + 2B/drive at +1Bh)
    push ax
    push cx
    push di
    push es
    cld
    push ds
    pop es
    mov di, dx
    xor al, al
    mov cx, 0x1B + 6            ; header (27B) + up to 3 drives (A:/B:/C:)
    rep stosb
    mov di, dx
    add di, 0x1B
    cmp byte [cs:disk_is_hdd], 1
    jne .d13_fdd_boot
    cmp byte [cs:hdd_drv_num], 0
    jne .d13_fdd_boot
    ; HDD1 boot: A:=0x80, B:=0x81 (if HDD2) else 0x90 (FDD0)
    mov byte [es:di], 0x80
    mov al, 0x90
    cmp byte [cs:hdd2_present], 1
    jne .d13_hdd_b
    mov al, 0x81
.d13_hdd_b:
    mov [es:di + 2], al
    jmp .d13_done
.d13_fdd_boot:
    mov al, [cs:boot_dev]
    mov [es:di], al
    mov byte [es:di + 2], 0x91
    cmp byte [cs:disk_is_hdd], 1
    jne .d13_done
    mov byte [es:di + 4], 0x80
.d13_done:
    pop es
    pop di
    pop cx
    pop ax
    iret
.get_tbl:
    push ax
    push bx
    push cx
    push si
    push di
    push ds
    push es
    test ax, ax
    jz .get_legacy
    call .dc_fnkey_range
    jc .get_done
    cld
    push ds
    pop es
    mov di, dx
    push cs
    pop ds
    mov si, fnkey_tbl
    add si, bx
    rep movsw
    jmp .get_done
.get_legacy:
    ; AX=0000h: legacy 386B layout (F1..F10 160B, Shift+F1..F10 160B, E0..E10 66B)
    cld
    push ds
    pop es
    mov di, dx
    push cs
    pop ds
    mov si, fnkey_tbl
    mov cx, 80                  ; F1..F10 (160B)
    rep movsw
    mov si, fnkey_tbl + 240
    mov cx, 80                  ; Shift+F1..F10 (160B)
    rep movsw
    mov si, fnkey_tbl + 480
    mov cx, 33                  ; E0..E10 (66B)
    rep movsw
.get_done:
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    iret
.set_tbl:
    push ax
    push bx
    push cx
    push si
    push di
    push ds
    push es
    test ax, ax
    jz .set_legacy
    call .dc_fnkey_range
    jc .set_done
    cld
    mov si, dx
    push cs
    pop es
    mov di, fnkey_tbl
    add di, bx
    rep movsw
    jmp .set_redraw
.set_legacy:
    cld
    mov si, dx
    push cs
    pop es
    mov di, fnkey_tbl
    mov cx, 80                  ; F1..F10 (160B)
    rep movsw
    mov di, fnkey_tbl + 240
    mov cx, 80                  ; Shift+F1..F10 (160B)
    rep movsw
    mov di, fnkey_tbl + 480
    mov cx, 33                  ; E0..E10 (66B)
    rep movsw
.set_redraw:
    push ds
    xor ax, ax
    mov ds, ax
    cmp byte [0x0711], 0
    pop ds
    je .set_done
    call draw_fnkey_bar
.set_done:
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    iret
; Input: AX = key selector (00FFh=all 546B, 1..20=F1..Shift+F10, 21..31=E0..E10)
; Output: CF=0, BX=byte offset in fnkey_tbl, CX=word count; or CF=1 if out of range
.dc_fnkey_range:
    cmp ax, 0x00FF
    jne .dc_single
    xor bx, bx
    mov cx, 273                 ; 546 / 2 words (15*16 + 15*16 + 11*6)
    clc
    ret
.dc_single:
    cmp ax, 10
    ja .dc_shift_f
    dec ax                      ; 0..9
    mov bx, ax
    mov cl, 4
    shl bx, cl                  ; offset = (AX-1) * 16
    mov cx, 8                   ; 16 / 2 words
    clc
    ret
.dc_shift_f:
    cmp ax, 20
    ja .dc_edit
    sub ax, 11                  ; 0..9
    mov bx, ax
    mov cl, 4
    shl bx, cl
    add bx, 240                 ; offset = 240 + (AX-11) * 16
    mov cx, 8                   ; 16 / 2 words
    clc
    ret
.dc_edit:
    cmp ax, 31
    ja .dc_oob
    sub ax, 21                  ; 0..10
    mov bl, 6
    mul bl                      ; AX = (AX-21) * 6
    add ax, 480
    mov bx, ax
    mov cx, 3                   ; 6 / 2 words
    clc
    ret
.dc_oob:
    stc
    ret

; Clear row 24 (function key line) to blank white (attr 0xE1)
clear_fnkey_bar:
    push ax
    push cx
    push di
    push es
    cld
    mov ax, TVRAM_CHAR
    mov es, ax
    mov di, 24 * 160
    mov ax, 0x0020
    mov cx, 80
    rep stosw
    mov ax, TVRAM_ATTR
    mov es, ax
    mov di, 24 * 160
    mov ax, 0x00E1
    mov cx, 80
    rep stosw
    pop es
    pop di
    pop cx
    pop ax
    ret

; Render F1..F10 FEh+5B labels from fnkey_tbl onto row 24 (attr 0xE5 reverse white)
; Layout: F1..F5 at cols 4,11,18,25,32; F6..F10 at cols 42,49,56,63,70 (6 cells each)
draw_fnkey_bar:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call clear_fnkey_bar
    push cs
    pop ds
    cld
    ; Select base offset: +0 (F1..F10) or +160 (Shift+F1..F10 / F11..F20)
    xor dx, dx
    push ds
    xor ax, ax
    mov ds, ax
    mov al, [0x053A]
    pop ds
    and al, 0x01
    mov [last_fk_shift], al
    jz .fk_base_ok
    mov dx, 240
.fk_base_ok:
    xor bx, bx                  ; key index 0..9
.fk_loop:
    mov si, bx
    mov cl, 4
    shl si, cl
    add si, fnkey_tbl
    add si, dx
    ; compute col = (bx < 5) ? (4 + bx*7) : (42 + (bx-5)*7)
    mov ax, bx
    cmp ax, 5
    jb .fk_left
    sub ax, 5
    mov cl, 7
    mul cl
    add ax, 42
    jmp .fk_col_ok
.fk_left:
    mov cl, 7
    mul cl
    add ax, 4
.fk_col_ok:
    shl ax, 1
    add ax, 24 * 160
    mov di, ax                  ; DI = TVRAM byte offset for button start
    ; fill 6-cell button background (spaces + attr 0xE5)
    push di
    mov ax, TVRAM_CHAR
    mov es, ax
    mov ax, 0x0020
    mov cx, 6
    rep stosw
    pop di
    push di
    mov ax, TVRAM_ATTR
    mov es, ax
    mov ax, 0x00E5
    mov cx, 6
    rep stosw
    pop di
    cmp byte [si], 0xFE
    jne .fk_next
    mov ax, TVRAM_CHAR
    mov es, ax
    inc si                      ; point to 5-byte label
    mov ch, 5                   ; remaining label bytes
    mov cl, 6                   ; remaining display cells
.fk_ch:
    test ch, ch
    jz .fk_next
    test cl, cl
    jz .fk_next
    lodsb
    dec ch
    ; Check Shift_JIS lead byte (81h..9Fh or E0h..FCh)
    cmp al, 0x81
    jb .fk_ank
    cmp al, 0x9F
    jbe .fk_sjis
    cmp al, 0xE0
    jb .fk_ank
    cmp al, 0xFC
    ja .fk_ank
.fk_sjis:
    test ch, ch
    jz .fk_ank
    cmp cl, 2
    jb .fk_next
    mov ah, al
    lodsb
    dec ch
    cmp ah, 0x9F
    jbe .fk_hi_lo
    sub ah, 0xB1
    jmp .fk_hi_m
.fk_hi_lo:
    sub ah, 0x71
.fk_hi_m:
    shl ah, 1
    inc ah
    cmp al, 0x9F
    jae .fk_tr_hi
    cmp al, 0x80
    jae .fk_tr_mid
    sub al, 0x1F
    jmp .fk_tr_ok
.fk_tr_mid:
    sub al, 0x20
    jmp .fk_tr_ok
.fk_tr_hi:
    inc ah
    sub al, 0x7E
.fk_tr_ok:
    sub ah, 0x20
    xchg al, ah                 ; AL = JIS hi - 20h, AH = JIS lo
    stosw
    or al, 0x80                 ; right half of full-width kanji
    stosw
    sub cl, 2
    jmp .fk_ch
.fk_ank:
    xor ah, ah
    stosw
    dec cl
    jmp .fk_ch
.fk_next:
    inc bx
    cmp bx, 10
    jb .fk_loop
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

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

; INT 2Fh: Multiplex interrupt (Phase 3.8: XMS 3.00 AX=4300h/4310h)
int2f_handler:
    cmp byte [cs:hma_mode], 0
    je .iret
    cmp byte [cs:cfg_xms], 0
    je .iret
    cmp ax, 0x4300
    je .xms_check
    cmp ax, 0x4310
    je .xms_entry_ptr
.iret:
    iret
.xms_check:
    mov al, 0x80                ; XMS driver installed
    iret
.xms_entry_ptr:
    push cs
    pop es
    mov bx, xms_entry
    iret

; Minimal XMS 3.00 driver entry point (far call, AH = function)
xms_entry:
    jmp short .dispatch
    nop
    nop
    nop
.dispatch:
    cmp ah, 0x00
    je .ver
    cmp ah, 0x01
    je .req_hma
    cmp ah, 0x02
    je .rel_hma
    cmp ah, 0x08
    je .query_emb
    xor ax, ax
    mov bl, 0x80                ; not implemented
    retf
.ver:
    mov ax, 0x0300              ; XMS 3.00
    mov bx, 0x0100              ; internal rev 1.00
    mov dx, 0x0001              ; HMA exists
    retf
.req_hma:
    xor ax, ax
    mov bl, 0x91                ; HMA already in use (kernel resides in HMA)
    retf
.rel_hma:
    xor ax, ax
    mov bl, 0x93                ; HMA not allocated by caller
    retf
.query_emb:
    push ds
    xor ax, ax
    mov ds, ax
    mov al, [ds:0x0401]         ; EXPMMSZ (128 KiB units above 1 MiB)
    xor ah, ah
    pop ds
    mov cl, 7
    shl ax, cl                  ; total extended KB
    cmp ax, 64
    jb .no_emb
    sub ax, 64                  ; reserve 64 KiB for HMA
    mov dx, ax
    xor bl, bl
    retf
.no_emb:
    xor ax, ax
    xor dx, dx
    mov bl, 0xA0                ; all extended memory allocated
    retf

; ============================================================================
; Built-in EMS 4.0 Driver (Phase 4.7, SPEC-0018, INT 67h)
; Uses 386 flat-limit temp PE copy to back 16 KiB pages at 0x00200000+.
; Page frame: C000:0000..CFFF:000F (phys pages 0..3; avoids IDE ROM at D800:0000).
; Device stub: 9E00:0000 (jmp far int67_handler), 9E00:000A = "EMMXXXX0".
; ============================================================================
EMS_STUB_SEG    equ 0x9E00
EMS_FRAME_SEG   equ 0xC000
EMS_POOL_PHYS   equ 0x00200000
EMS_MAX_PAGES   equ 64
EMS_MAX_HANDLES equ 8

ems_sig:          db "EMMXXXX0"
ems_active:       db 0
ems_total_pages:  dw 0
ems_free_pages:   dw 0
ems_phys_pool:    times 4 dw 0xFFFF
ems_handle_cnt:   times (EMS_MAX_HANDLES + 1) db 0
ems_handle_names: times (EMS_MAX_HANDLES * 8) db 0
ems_page_owner:   times EMS_MAX_PAGES db 0
ems_page_log:     times EMS_MAX_PAGES db 0

align 8
ems_gdt:
    dd 0, 0                     ; 0x00: null descriptor
    dw 0xFFFF, 0x0000           ; 0x08: 4 GiB flat RW data descriptor
    db 0x00, 0x92, 0xCF, 0x00
ems_gdtr:
    dw 15                       ; limit = 2 * 8 - 1
    dd 0                        ; linear base filled at runtime

cpu 386
ems_init:
    cmp byte [cs:hma_mode], 0
    je .skip
    cmp byte [cs:cfg_ems], 0
    je .skip
    push ds
    push es
    push ax
    push bx
    push cx
    push si
    push di
    ; Need at least 3 MiB extended (EXPMMSZ >= 24 units of 128 KiB)
    xor ax, ax
    mov ds, ax
    mov al, [0x0401]
    cmp al, 24
    jb .init_done
    ; Compute available pages starting at 2 MiB (8 units above 1 MiB)
    xor ah, ah
    sub ax, 8
    shl ax, 3                   ; * 8 (128 KiB / 16 KiB)
    cmp ax, EMS_MAX_PAGES
    jbe .cap_ok
    mov ax, EMS_MAX_PAGES
.cap_ok:
    mov [cs:ems_total_pages], ax
    mov [cs:ems_free_pages], ax
    mov byte [cs:ems_active], 1

    ; Compute linear base of ems_gdt into ems_gdtr+2
    xor eax, eax
    mov ax, cs
    shl eax, 4
    add eax, ems_gdt
    mov [cs:ems_gdtr + 2], eax

    ; Populate stub segment at EMS_STUB_SEG:0000
    ; 0000: EA <off> <seg>  (far jmp cs:int67_handler)
    ; 000A: "EMMXXXX0"
    mov ax, EMS_STUB_SEG
    mov es, ax
    mov byte [es:0x0000], 0xEA
    mov word [es:0x0001], int67_handler
    mov word [es:0x0003], cs
    push cs
    pop ds
    mov si, ems_sig
    mov di, 0x000A
    mov cx, 8
    cld
    rep movsb

    ; Install IVT[67h] -> EMS_STUB_SEG:0000
    xor ax, ax
    mov es, ax
    mov word [es:0x67 * 4], 0x0000
    mov word [es:0x67 * 4 + 2], EMS_STUB_SEG

.init_done:
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    pop es
    pop ds
.skip:
    ret

; Copy 16 KiB from linear ESI to linear EDI using temporary PE=1 flat segments.
; Preserves all GPRs, DS, ES, IF.
ems_copy_16k:
    pushfd
    push eax
    push ecx
    push esi
    push edi
    push ds
    push es
    cli
    lgdt [cs:ems_gdtr]
    mov eax, cr0
    or al, 1
    mov cr0, eax
    jmp short .pe_flush
.pe_flush:
    mov ax, 0x08
    mov ds, ax
    mov es, ax
    mov ecx, 4096               ; 4096 * 4 = 16384 bytes
    cld
    a32 rep movsd
    mov eax, cr0
    and al, 0xFE
    mov cr0, eax
    jmp short .rm_flush
.rm_flush:
    pop es
    pop ds
    pop edi
    pop esi
    pop ecx
    pop eax
    popfd
    ret

int67_handler:
    cmp byte [cs:ems_active], 0
    je .bad_fn
    cmp ah, 0x40
    je .status
    cmp ah, 0x41
    je .frame
    cmp ah, 0x42
    je .free_count
    cmp ah, 0x43
    je .alloc
    cmp ah, 0x44
    je .map
    cmp ah, 0x45
    je .dealloc
    cmp ah, 0x46
    je .version
    cmp ah, 0x47
    je .ok
    cmp ah, 0x48
    je .ok
    cmp ah, 0x4B
    je .handle_count
    cmp ah, 0x4C
    je .handle_pages
    cmp ah, 0x4D
    je .all_handle_pages
    cmp ah, 0x53
    je .handle_name
.bad_fn:
    mov ah, 0x84                ; undefined function
    iret
.ok:
    xor ah, ah
    iret
.status:
    xor ah, ah
    iret
.frame:
    mov bx, EMS_FRAME_SEG
    xor ah, ah
    iret
.free_count:
    mov bx, [cs:ems_free_pages]
    mov dx, [cs:ems_total_pages]
    xor ah, ah
    iret
.version:
    mov al, 0x40                ; LIM EMS 4.0
    xor ah, ah
    iret

.alloc:
    ; BX = requested pages -> DX = handle (1..8)
    test bx, bx
    jz .alloc_zero
    cmp bx, [cs:ems_total_pages]
    ja .alloc_oom_total
    cmp bx, [cs:ems_free_pages]
    ja .alloc_oom_free
    push cx
    push si
    push di
    ; Find free handle slot 1..EMS_MAX_HANDLES
    mov si, 1
.find_h:
    cmp si, EMS_MAX_HANDLES
    ja .alloc_no_handle
    cmp byte [cs:ems_handle_cnt + si], 0
    je .got_h
    inc si
    jmp .find_h
.got_h:
    ; Allocate BX free pages
    mov dx, si                  ; DX = handle
    mov cx, bx                  ; CX = remaining pages to assign
    xor di, di                  ; DI = logical page index
    xor si, si                  ; SI = pool index
.alloc_loop:
    test cx, cx
    jz .alloc_done
    cmp byte [cs:ems_page_owner + si], 0
    jne .alloc_next
    mov byte [cs:ems_page_owner + si], dl
    push ax
    mov ax, di
    mov byte [cs:ems_page_log + si], al
    pop ax
    inc di
    dec cx
.alloc_next:
    inc si
    cmp si, [cs:ems_total_pages]
    jb .alloc_loop
.alloc_done:
    mov si, dx
    mov [cs:ems_handle_cnt + si], bl
    sub [cs:ems_free_pages], bx
    pop di
    pop si
    pop cx
    xor ah, ah
    iret
.alloc_no_handle:
    pop di
    pop si
    pop cx
    mov ah, 0x85                ; no more handles
    iret
.alloc_zero:
    mov ah, 0x89                ; zero pages requested
    iret
.alloc_oom_total:
    mov ah, 0x87                ; more than total
    iret
.alloc_oom_free:
    mov ah, 0x88                ; more than available
    iret

.map:
    ; AL = phys (0..3), BX = log_page (0xFFFF = unmap), DX = handle
    cmp al, 4
    jae .map_bad_phys
    push cx
    push si
    push di
    push esi
    push edi
    ; Save phys in CL (0..3)
    mov cl, al
    xor ch, ch
    mov di, cx
    shl di, 1                   ; word offset into ems_phys_pool
    ; Step 1: flush currently mapped page in this frame slot back to pool
    mov si, [cs:ems_phys_pool + di]
    cmp si, 0xFFFF
    je .map_flushed
    push ebx
    push edx
    movzx esi, si
    shl esi, 14                 ; * 16384
    add esi, EMS_POOL_PHYS
    movzx edx, cl
    shl edx, 14
    add edx, (EMS_FRAME_SEG << 4)
    ; swap: src=frame(edx), dst=pool(esi)
    push esi
    push edi
    mov edi, esi
    mov esi, edx
    call ems_copy_16k
    pop edi
    pop esi
    pop edx
    pop ebx
    mov word [cs:ems_phys_pool + di], 0xFFFF
.map_flushed:
    ; Step 2: if BX == 0xFFFF, unmap complete
    cmp bx, 0xFFFF
    je .map_ok
    ; Validate handle
    cmp dx, 1
    jb .map_bad_handle
    cmp dx, EMS_MAX_HANDLES
    ja .map_bad_handle
    push bx
    mov bx, dx
    mov ch, [cs:ems_handle_cnt + bx]
    pop bx
    test ch, ch
    jz .map_bad_handle
    ; Validate logical page < handle_cnt
    cmp bh, 0
    jne .map_bad_log
    cmp bl, ch
    jae .map_bad_log
    ; Find pool index with owner==dl && log==bl
    xor si, si
.map_find:
    cmp si, [cs:ems_total_pages]
    jae .map_bad_log
    cmp byte [cs:ems_page_owner + si], dl
    jne .map_find_next
    cmp byte [cs:ems_page_log + si], bl
    je .map_found
.map_find_next:
    inc si
    jmp .map_find
.map_found:
    ; Copy pool[si] -> frame[cl]
    mov [cs:ems_phys_pool + di], si
    movzx esi, si
    shl esi, 14
    add esi, EMS_POOL_PHYS
    movzx edi, cl
    shl edi, 14
    add edi, (EMS_FRAME_SEG << 4)
    call ems_copy_16k
.map_ok:
    pop edi
    pop esi
    pop di
    pop si
    pop cx
    xor ah, ah
    iret
.map_bad_phys:
    mov ah, 0x8B
    iret
.map_bad_handle:
    pop edi
    pop esi
    pop di
    pop si
    pop cx
    mov ah, 0x83
    iret
.map_bad_log:
    pop edi
    pop esi
    pop di
    pop si
    pop cx
    mov ah, 0x8A
    iret

.dealloc:
    ; DX = handle
    cmp dx, 1
    jb .dealloc_bad
    cmp dx, EMS_MAX_HANDLES
    ja .dealloc_bad
    push bx
    push cx
    push si
    push di
    mov bx, dx
    mov cl, [cs:ems_handle_cnt + bx]
    test cl, cl
    jz .dealloc_bad_pop
    ; Invalidate any physical frame slots mapped to this handle
    xor di, di
.dealloc_inv:
    cmp di, 8
    jae .dealloc_inv_done
    mov si, [cs:ems_phys_pool + di]
    cmp si, 0xFFFF
    je .dealloc_inv_next
    cmp byte [cs:ems_page_owner + si], dl
    jne .dealloc_inv_next
    mov word [cs:ems_phys_pool + di], 0xFFFF
.dealloc_inv_next:
    add di, 2
    jmp .dealloc_inv
.dealloc_inv_done:
    ; Free all pool pages owned by DL
    xor si, si
.dealloc_free:
    cmp si, [cs:ems_total_pages]
    jae .dealloc_done
    cmp byte [cs:ems_page_owner + si], dl
    jne .dealloc_free_next
    mov byte [cs:ems_page_owner + si], 0
    mov byte [cs:ems_page_log + si], 0
    inc word [cs:ems_free_pages]
.dealloc_free_next:
    inc si
    jmp .dealloc_free
.dealloc_done:
    mov byte [cs:ems_handle_cnt + bx], 0
    pop di
    pop si
    pop cx
    pop bx
    xor ah, ah
    iret
.dealloc_bad_pop:
    pop di
    pop si
    pop cx
    pop bx
.dealloc_bad:
    mov ah, 0x83
    iret

.handle_count:
    push si
    xor bx, bx
    mov si, 1
.hc_loop:
    cmp si, EMS_MAX_HANDLES
    ja .hc_done
    cmp byte [cs:ems_handle_cnt + si], 0
    je .hc_next
    inc bx
.hc_next:
    inc si
    jmp .hc_loop
.hc_done:
    pop si
    xor ah, ah
    iret

.handle_pages:
    cmp dx, 1
    jb .hp_bad
    cmp dx, EMS_MAX_HANDLES
    ja .hp_bad
    push si
    mov si, dx
    mov bl, [cs:ems_handle_cnt + si]
    xor bh, bh
    pop si
    test bx, bx
    jz .hp_bad
    xor ah, ah
    iret
.hp_bad:
    mov ah, 0x83
    iret

.all_handle_pages:
    push si
    push di
    xor bx, bx
    mov si, 1
.ahp_loop:
    cmp si, EMS_MAX_HANDLES
    ja .ahp_done
    mov al, [cs:ems_handle_cnt + si]
    test al, al
    jz .ahp_next
    mov [es:di], si
    mov [es:di + 2], al
    mov byte [es:di + 3], 0
    add di, 4
    inc bx
.ahp_next:
    inc si
    jmp .ahp_loop
.ahp_done:
    pop di
    pop si
    xor ah, ah
    iret

.handle_name:
    cmp dx, 1
    jb .hn_bad
    cmp dx, EMS_MAX_HANDLES
    ja .hn_bad
    push cx
    push si
    push di
    push ds
    push es
    mov bx, dx
    dec bx
    shl bx, 3
    add bx, ems_handle_names
    cmp al, 0
    je .hn_get
    cmp al, 1
    je .hn_set
    pop es
    pop ds
    pop di
    pop si
    pop cx
    mov ah, 0x8F
    iret
.hn_get:
    push cs
    pop ds
    mov si, bx
    mov cx, 8
    cld
    rep movsb
    jmp .hn_done
.hn_set:
    push cs
    pop es
    mov di, bx
    mov cx, 8
    cld
    rep movsb
.hn_done:
    pop es
    pop ds
    pop di
    pop si
    pop cx
    xor ah, ah
    iret
.hn_bad:
    mov ah, 0x83
    iret
cpu 8086

int21_handler:
    sti
    cld
    cmp ah, 0x00
    je int21_exit_common
    cmp ah, 0x01
    je .fn_01
    cmp ah, 0x02
    je .fn_02
    cmp ah, 0x03
    je .fn_03
    cmp ah, 0x04
    je .fn_04
    cmp ah, 0x05
    je .fn_05
    cmp ah, 0x06
    je .fn_06
    cmp ah, 0x07
    je .fn_07
    cmp ah, 0x08
    je .fn_07
    cmp ah, 0x09
    je .fn_09
    cmp ah, 0x0A
    je .fn_0a
    cmp ah, 0x0B
    je .fn_0b
    cmp ah, 0x0C
    je .fn_0c
    cmp ah, 0x0D
    je .fn_0d
    cmp ah, 0x0E
    je .fn_0e
    cmp ah, 0x0F
    je .fn_0f
    cmp ah, 0x10
    je .fn_10
    cmp ah, 0x11
    je .fn_11_12
    cmp ah, 0x12
    je .fn_11_12
    cmp ah, 0x13
    je .fn_13
    cmp ah, 0x14
    je .fn_fcb_eof
    cmp ah, 0x15
    je .fn_10
    cmp ah, 0x16
    je .fn_16
    cmp ah, 0x17
    je .fn_17
    cmp ah, 0x19
    je .fn_19
    cmp ah, 0x1A
    je .fn_1a
    cmp ah, 0x1B
    je .fn_1b
    cmp ah, 0x1C
    je .fn_1b
    cmp ah, 0x1F
    je .fn_1f
    cmp ah, 0x21
    je .fn_fcb_eof
    cmp ah, 0x22
    je .fn_10
    cmp ah, 0x23
    je .fn_23
    cmp ah, 0x24
    je .fn_10
    cmp ah, 0x25
    je .fn_25
    cmp ah, 0x26
    je .fn_26
    cmp ah, 0x27
    je .fn_fcb_eof
    cmp ah, 0x28
    je .fn_10
    cmp ah, 0x29
    je .fn_29
    cmp ah, 0x2A
    je .fn_2a
    cmp ah, 0x2B
    je .fn_2b
    cmp ah, 0x2C
    je .fn_2c
    cmp ah, 0x2D
    je .fn_2d
    cmp ah, 0x2E
    je .fn_2e
    cmp ah, 0x2F
    je .fn_2f
    cmp ah, 0x30
    je .fn_30
    cmp ah, 0x31
    je int21_tsr_common
    cmp ah, 0x32
    je .fn_32
    cmp ah, 0x33
    je .fn_33
    cmp ah, 0x34
    je .fn_34
    cmp ah, 0x35
    je .fn_35
    cmp ah, 0x36
    je .fn_36
    cmp ah, 0x37
    je .fn_37
    cmp ah, 0x38
    je .fn_38
    cmp ah, 0x39
    je .fn_39
    cmp ah, 0x3A
    je .fn_3a
    cmp ah, 0x3B
    je .fn_3b
    cmp ah, 0x3C
    je .fn_3c
    cmp ah, 0x3D
    je .fn_3d
    cmp ah, 0x3E
    je .fn_3e
    cmp ah, 0x3F
    je .fn_3f
    cmp ah, 0x40
    je .fn_40
    cmp ah, 0x41
    je .fn_41
    cmp ah, 0x42
    je .fn_42
    cmp ah, 0x43
    je .fn_43
    cmp ah, 0x44
    je .fn_44
    cmp ah, 0x45
    je .fn_45
    cmp ah, 0x46
    je .fn_46
    cmp ah, 0x47
    je .fn_47
    cmp ah, 0x48
    je .fn_48
    cmp ah, 0x49
    je .fn_49
    cmp ah, 0x4A
    je .fn_4a
    cmp ah, 0x4B
    je .fn_4b
    cmp ah, 0x4C
    je int21_exit_common
    cmp ah, 0x4D
    je .fn_4d
    cmp ah, 0x4E
    je .fn_4e
    cmp ah, 0x4F
    je .fn_4f
    cmp ah, 0x50
    je .fn_50
    cmp ah, 0x51
    je .fn_62
    cmp ah, 0x52
    je .fn_52
    cmp ah, 0x53
    je .fn_53
    cmp ah, 0x54
    je .fn_54
    cmp ah, 0x55
    je .fn_55
    cmp ah, 0x56
    je .fn_56
    cmp ah, 0x57
    je .fn_57
    cmp ah, 0x58
    je .fn_58
    cmp ah, 0x59
    je .fn_59
    cmp ah, 0x5A
    je .fn_5a
    cmp ah, 0x5B
    je .fn_5b
    cmp ah, 0x5C
    je .fn_5c
    cmp ah, 0x5D
    je .fn_5d
    cmp ah, 0x5E
    je .fn_5e
    cmp ah, 0x60
    je .fn_60
    cmp ah, 0x62
    je .fn_62
    cmp ax, 0x6300
    je .fn_6300
    cmp ah, 0x65
    je .fn_65
    cmp ax, 0x6601
    je .fn_6601
    cmp ax, 0x6602
    je .fn_6602
    cmp ah, 0x67
    je .fn_67
    cmp ah, 0x68
    je .fn_68
    cmp ah, 0x71
    je .fn_71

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
    call stdout_put_al
    pop ax
    mov al, dl
    iret

.fn_03:
    ; AUX Input via PC-98 INT 19h AH=04h (SPEC-0049)
    mov ah, 0x04
    int 0x19
    iret

.fn_04:
    ; AUX Output via PC-98 INT 19h AH=03h (SPEC-0049)
    push ax
    mov al, dl
    mov ah, 0x03
    int 0x19
    pop ax
    iret

.fn_05:
    ; Printer output: DL = char -> only call PC-98 INT 1Ah if printer READY (port 42h bit 2)
    push ax
    in al, 0x42
    test al, 0x04
    jz .fn05_done
    mov al, dl
    mov ah, 0x30                ; PC-98 INT 1Ah printer char out
    int 0x1A
.fn05_done:
    pop ax
    iret

.fn_5c:
    ; Record lock/unlock with 16-slot overlap tracking (SPEC-0047)
    ; AL=00h lock, AL=01h unlock, BX=handle, DX=offset_lo, DI=len_lo
    cmp bx, FTAB_MAX_HDL
    ja .fn5c_bad
    cmp al, 0x01
    ja .fn5c_badfn
    push bx
    push cx
    push dx
    push si
    push di
    push ax                     ; save AL (0=lock, 1=unlock)
    test al, al
    jnz .fn5c_unlock

    ; Lock: reject overlapping active range on same handle
    mov si, lock_tab
    mov cx, 16
.fn5c_ovl:
    cmp byte [cs:si + 6], 1
    jne .fn5c_ovl_next
    cmp [cs:si], bx
    jne .fn5c_ovl_next
    ; Check overlap: new_start < ex_end && ex_start < new_end
    mov ax, [cs:si + 2]         ; ex_start
    add ax, [cs:si + 4]         ; ex_end
    cmp dx, ax
    jae .fn5c_ovl_next          ; new_start >= ex_end -> ok
    mov ax, dx
    add ax, di                  ; new_end
    cmp [cs:si + 2], ax
    jae .fn5c_ovl_next          ; ex_start >= new_end -> ok
    jmp .fn5c_viol
.fn5c_ovl_next:
    add si, 7
    loop .fn5c_ovl

    ; Find free slot
    mov si, lock_tab
    mov cx, 16
.fn5c_free:
    cmp byte [cs:si + 6], 0
    je .fn5c_store
    add si, 7
    loop .fn5c_free
    jmp .fn5c_viol
.fn5c_store:
    mov [cs:si], bx
    mov [cs:si + 2], dx
    mov [cs:si + 4], di
    mov byte [cs:si + 6], 1
    jmp .fn5c_ok

.fn5c_unlock:
    mov si, lock_tab
    mov cx, 16
.fn5c_ufind:
    cmp byte [cs:si + 6], 1
    jne .fn5c_unext
    cmp [cs:si], bx
    jne .fn5c_unext
    cmp [cs:si + 2], dx
    jne .fn5c_unext
    cmp [cs:si + 4], di
    jne .fn5c_unext
    mov byte [cs:si + 6], 0
    jmp .fn5c_ok
.fn5c_unext:
    add si, 7
    loop .fn5c_ufind

.fn5c_viol:
    pop ax
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    mov word [cs:last_err_ax], 0x0021
    mov ax, 0x0021              ; lock violation
    call iret_set_cf
    iret
.fn5c_ok:
    pop ax
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn5c_badfn:
    mov word [cs:last_err_ax], 0x0001
    mov ax, 0x0001
    call iret_set_cf
    iret
.fn5c_bad:
    mov word [cs:last_err_ax], 0x0006
    mov ax, 0x0006
    call iret_set_cf
    iret

.fn_06:
    cmp dl, 0xFF
    jne .fn_02
    call kbd_poll
    jz .fn_06_empty
    call kbd_getc               ; consume the key (per MS-DOS AH=06h DL=FFh spec)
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
    call stdout_put_al
    jmp .fn_09_loop
.fn_09_done:
    pop si
    pop ax
    iret

.fn_0a:
    ; Buffered keyboard input: DS:DX -> [max][actual][buf...]
    push ax
    push bx
    push cx
    push si
    mov si, dx
    mov cl, [si]                ; max bytes (including CR)
    xor ch, ch
    xor bx, bx                  ; actual bytes stored
    test cl, cl
    jz .fn0a_done
.fn0a_loop:
    call kbd_getc
    cmp al, 0x0D
    je .fn0a_cr
    cmp al, 0x08
    je .fn0a_bs
    mov dl, cl
    dec dl                      ; reserve 1 byte for CR
    cmp bl, dl
    jae .fn0a_loop
    mov [si + bx + 2], al
    inc bx
    call kbd_echo_al
    jmp .fn0a_loop
.fn0a_bs:
    test bx, bx
    jz .fn0a_loop
    dec bx
    mov al, 0x08
    call kbd_echo_al
    jmp .fn0a_loop
.fn0a_cr:
    mov byte [si + bx + 2], 0x0D
    mov [si + 1], bl
    call kbd_echo_al
.fn0a_done:
    pop si
    pop cx
    pop bx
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

.fn_0c:
    ; Flush keyboard buffer then invoke AL (01h/06h/07h/08h/0Ah)
    mov byte [cs:kbd_seq_pos], 0
    mov byte [cs:kbd_seq_len], 0
    push ax
.fn0c_flush:
    call kbd_poll
    jz .fn0c_empty
    call kbd_getc
    jmp .fn0c_flush
.fn0c_empty:
    pop ax
    cmp al, 0x01
    je .fn_01
    cmp al, 0x06
    je .fn_06
    cmp al, 0x07
    je .fn_07
    cmp al, 0x08
    je .fn_07
    cmp al, 0x0A
    je .fn_0a
    xor al, al
    iret

.fn_0d:
    call flush_dirty_meta
    mov byte [cs:fat_root_cached_drv], 0xFF
    mov word [cs:tmp_cache_cl], 0
    call iret_clr_cf
    iret

.fn_0e:
    ; Select default drive (0=A:, 1=B:, 2=C: if HDD mounted) -> returns AL = num_drives
    cmp dl, [cs:num_drives]
    jae .fn_0e_done
    mov [cs:cur_drive], dl
    mov word [cs:tmp_cache_cl], 0
    mov byte [cs:fat_root_cached_drv], 0xFF
    push ax
    mov al, 'A'
    add al, dl
    mov [cs:msg_prompt], al
    mov [cs:msg_dir_hdr + 13], al
    pop ax
.fn_0e_done:
    mov al, [cs:num_drives]
    iret

.fn_2a:
    ; Get Date via software override (AH=2Bh) or PC-98 INT 1Ch AH=00h (uPD4990A RTC, SPEC-0031)
    cmp byte [cs:sw_date_set], 1
    jne .fn2a_rtc
    mov cx, [cs:sw_year]
    mov dh, [cs:sw_month]
    mov dl, [cs:sw_day]
    xor al, al
    iret
.fn2a_rtc:
    push bx
    push bp
    push es
    sub sp, 6
    mov bx, sp
    push ss
    pop es
    xor ah, ah
    int 0x1C                    ; ES:BX -> [yr_bcd, (mon<<4)|dow, day_bcd, hr, min, sec]
    mov bp, sp
    mov al, [ss:bp + 1]         ; (month << 4) | weekday
    mov ah, al
    mov cl, 4
    shr ah, cl                  ; month (1..12)
    mov dl, [ss:bp + 2]         ; day BCD
    test ah, ah
    jz .fn2a_fallback
    test dl, dl
    jz .fn2a_fallback
    ; Valid RTC reading
    push ax                     ; AH=month, AL=raw(mon|dow)
    mov al, dl
    call bcd_to_bin
    mov dl, al                  ; DL = day (1..31)
    mov al, [ss:bp + 0]         ; year BCD (00..99)
    call bcd_to_bin
    xor ah, ah
    cmp al, 80
    jae .fn2a_19xx
    add ax, 2000
    jmp .fn2a_yr_ok
.fn2a_19xx:
    add ax, 1900
.fn2a_yr_ok:
    mov cx, ax                  ; CX = year
    pop ax
    mov dh, ah                  ; DH = month
    and al, 0x0F                ; AL = weekday (0=Sun..6=Sat)
    jmp .fn2a_out
.fn2a_fallback:
    mov cx, 2026
    mov dh, 12
    mov dl, 26
    mov al, 6                   ; Saturday
.fn2a_out:
    add sp, 6
    pop es
    pop bp
    pop bx
    iret

.fn_2c:
    ; Get Time via software override (AH=2Dh) or PC-98 INT 1Ch AH=00h (uPD4990A RTC, SPEC-0031)
    cmp byte [cs:sw_time_set], 1
    jne .fn2c_rtc
    mov ch, [cs:sw_hour]
    mov cl, [cs:sw_min]
    mov dh, [cs:sw_sec]
    mov dl, [cs:sw_hsec]
    iret
.fn2c_rtc:
    push bx
    push bp
    push es
    sub sp, 6
    mov bx, sp
    push ss
    pop es
    xor ah, ah
    int 0x1C
    mov bp, sp
    mov al, [ss:bp + 1]         ; (month << 4) | dow
    or al, [ss:bp + 2]          ; day
    test al, al
    jz .fn2c_fallback
    mov al, [ss:bp + 3]         ; hour BCD
    call bcd_to_bin
    mov ch, al
    mov al, [ss:bp + 4]         ; minute BCD
    call bcd_to_bin
    mov cl, al
    mov al, [ss:bp + 5]         ; second BCD
    call bcd_to_bin
    mov dh, al
    xor dl, dl                  ; hundredths = 0
    jmp .fn2c_out
.fn2c_fallback:
    mov ch, 12
    mov cl, 0
    mov dh, 0
    mov dl, 0
.fn2c_out:
    add sp, 6
    pop es
    pop bp
    pop bx
    iret

.fn_2e:
    mov [cs:verify_flag], al
    iret

.fn_34:
    ; Get Address of InDOS Flag -> ES:BX = CS:indos_flag
    push cs
    pop es
    mov bx, indos_flag
    iret

.fn_33:
    cmp al, 0x00
    je .fn33_get
    cmp al, 0x01
    je .fn33_set
    cmp al, 0x06
    je .fn33_ver
    mov al, 0xFF
    iret
.fn33_get:
    mov dl, [cs:break_flag]
    iret
.fn33_set:
    mov [cs:break_flag], dl
    iret
.fn33_ver:
    mov bl, 3
    mov bh, 30
    xor dx, dx
    iret

.fn_36:
    ; Get Disk Free Space: DL=0 (default), 1=A:, 2=B:, 3=C: (if HDD mounted)
    push ds
    push es
    push si
    push di
    push cs
    pop ds
    mov al, [cur_drive]
    push ax                     ; save original cur_drive
    test dl, dl
    jz .fn36_have_drv
    cmp dl, [num_drives]
    ja .fn36_bad_drv
    mov al, dl
    dec al
.fn36_have_drv:
    mov [cur_drive], al
    call load_fat_and_root
    jc .fn36_err
    call is_cur_fat16
    je .fn36_fat16

    ; FAT12 (FDD: dynamic geometry from fdd_* BPB; 1.2MB 2HD / 1.44MB / 2DD)
    mov ax, FAT_SEG
    mov es, ax
    xor bx, bx                  ; free cluster count
    mov cx, 2                   ; start cluster 2
    mov di, [fdd_max_cl]        ; upper bound (exclusive)
.fn36_loop:
    cmp cx, di
    jae .fn36_done_fdd
    mov ax, cx
    call next_fat12_cluster
    test ax, ax
    jnz .fn36_used
    inc bx
.fn36_used:
    inc cx
    jmp .fn36_loop
.fn36_done_fdd:
    xor ah, ah
    mov al, [fdd_spc]           ; sectors per cluster
    mov cx, [fdd_bps]           ; bytes per sector
    mov dx, [fdd_max_cl]
    sub dx, 2                   ; total data clusters
    jmp .fn36_out

.fn36_fat16:
    ; FAT16 (HDD: spc=disk_spc, bps=512, total_clusters=disk_max_cl-2)
    mov ax, FAT_SEG
    mov es, ax
    xor di, di                  ; DI = free cluster count
    mov cx, 2                   ; CX = current cluster
    mov si, [disk_max_cl]       ; SI = upper bound (exclusive)
.fn36_f16_loop:
    cmp cx, si
    jae .fn36_f16_done
    mov bx, cx
    push cx
    mov cl, 8
    shr bx, cl                  ; BX = FAT16 sector index
    pop cx
    call load_hdd_fat_sec
    mov bx, cx
    and bx, 0x00FF
    shl bx, 1
    cmp word [es:bx], 0
    jne .fn36_f16_used
    inc di
.fn36_f16_used:
    inc cx
    jmp .fn36_f16_loop
.fn36_f16_done:
    mov bx, di                  ; BX = free cluster count
    xor ah, ah
    mov al, [disk_spc]          ; AX = sectors per cluster
    mov cx, 512                 ; CX = bytes per sector
    mov dx, [disk_max_cl]
    sub dx, 2                   ; DX = total data clusters
.fn36_out:
    pop si                      ; restore original cur_drive
    push ax
    mov ax, si
    mov [cur_drive], al
    pop ax
    pop di
    pop si
    pop es
    pop ds
    iret
.fn36_bad_drv:
.fn36_err:
    pop ax
    mov [cur_drive], al
    mov ax, 0xFFFF
    pop di
    pop si
    pop es
    pop ds
    iret

.fn_38:
    ; Get Country Info (Japan = 81, SPEC-0042)
    push di
    push si
    push ds
    push es
    push ds
    pop es
    mov di, dx
    push cx
    push cs
    pop ds
    mov si, country_info_jp
    mov cx, 17
    rep movsw
    pop cx
    mov ax, 81
    mov bx, 81
    pop es
    pop ds
    pop si
    pop di
    call iret_clr_cf
    iret

.fn_40:
    ; WRITE: BX=handle, CX=count, DS:DX=caller buf -> AX=bytes written
    cmp bx, 1
    jne .fn40_chk2
    cmp word [cs:redir_hdl_1], 0xFFFF
    je .fn40_con
    cmp word [cs:redir_hdl_1], 0xFFFE
    je .fn40_nul
    mov bx, [cs:redir_hdl_1]
    jmp .fn40_file
.fn40_chk2:
    cmp bx, 2
    jne .fn40_file
    cmp word [cs:redir_hdl_2], 0xFFFF
    je .fn40_con
    cmp word [cs:redir_hdl_2], 0xFFFE
    je .fn40_nul
    mov bx, [cs:redir_hdl_2]
.fn40_file:

    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Save caller buf ES:DI = caller DS:DX
    push ds
    pop es
    mov di, dx
    push cs
    pop ds

    cmp bx, 5
    jb .fn40_bad
    cmp bx, FTAB_MAX_HDL
    ja .fn40_bad
    sub bx, 5
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax
    cmp byte [si], 0
    je .fn40_bad
    cmp byte [si], 2            ; NUL device: discard all bytes
    je .fn40_nul_pop

    mov al, [si + 1]            ; handle drive (0=A:, 1=B:)
    call switch_to_hdl_drv

    mov word [read_total], 0
    test cx, cx
    jnz .fn40_nonzero

    ; CX=0: truncate file at current pos (MS-DOS AH=40h contract, 32-bit)
    call load_fat_and_root
    jc .fn40_ioerr
    call ftab_slot_word_idx
    mov dx, [cs:ftab_pos_hi + bx]
    mov [cs:ftab_size_hi + bx], dx
    mov ax, [si + 8]            ; pos_lo
    mov [si + 6], ax            ; size_lo = pos_lo
    or dx, ax
    jnz .fn40_trunc_mid
    ; pos == 0: free entire chain and clear first/curr cluster
    mov ax, [si + 2]
    call free_fat12_chain
    mov word [si + 2], 0
    mov word [si + 4], 0
    jmp .fn40_sync
.fn40_trunc_mid:
    ; pos_lo > 0: free clusters strictly after curr_cluster and mark EOC
    mov ax, [si + 4]
    cmp ax, 2
    jb .fn40_sync
    call is_eoc_cluster
    jc .fn40_sync
    push ax
    call next_fat12_cluster
    cmp ax, 2
    jb .fn40_trunc_eoc
    call is_eoc_cluster
    jc .fn40_trunc_eoc
    call free_fat12_chain
.fn40_trunc_eoc:
    pop ax
    mov dx, 0x0FFF
    call is_cur_fat16
    jne .fn40_trunc_mark
    mov dx, 0xFFFF
.fn40_trunc_mark:
    call set_fat12_cluster
    jmp .fn40_sync

.fn40_nonzero:
    push cx
    call load_fat_and_root
    pop cx
    jc .fn40_ioerr

.fn40_loop:
    test cx, cx
    jz .fn40_sync
    ; If pos > 0 is at an exact cluster boundary, ensure curr_cluster
    ; points to cluster index (pos / cluster_bytes), allocating if needed.
    call ftab_slot_word_idx
    mov ax, [si + 8]
    or ax, [cs:ftab_pos_hi + bx]
    jz .fn40_check_first
    push cx
    call get_cluster_bytes
    mov bx, ax
    dec bx
    test [si + 8], bx
    jnz .fn40_pos_ok
    ; target cluster index = (pos_hi:pos_lo) / cluster_bytes
    push dx
    call ftab_slot_word_idx
    mov dx, [cs:ftab_pos_hi + bx]
    mov bx, ax                  ; BX = cluster_bytes
    mov ax, [si + 8]
    call div_u32_u16            ; DX:AX = hops from first_cluster
    mov cx, ax                  ; CX = hops (16-bit cluster count)
    pop dx
    mov ax, [si + 2]            ; AX = first_cluster
    cmp ax, 2
    jb .fn40_pos_ok
    xor bx, bx                  ; BX = prev cluster
.fn40_walk_cl:
    test cx, cx
    jz .fn40_walk_done
    mov bx, ax
    push bx
    push cx
    call next_fat12_cluster
    pop cx
    pop bx
    dec cx
    cmp ax, 2
    jb .fn40_walk_alloc
    call is_eoc_cluster
    jc .fn40_walk_alloc
    jmp .fn40_walk_cl
.fn40_walk_alloc:
    push bx
    push cx
    call alloc_free_cluster
    pop cx
    pop bx
    jc .fn40_walk_fail
    push ax
    push cx
    mov dx, ax
    mov ax, bx
    call set_fat12_cluster
    pop cx
    pop ax
    test cx, cx
    jnz .fn40_walk_cl
.fn40_walk_done:
    mov [si + 4], ax
    pop cx
    jmp .fn40_have_cl
.fn40_walk_fail:
    pop cx
    jmp .fn40_sync
.fn40_pos_ok:
    pop cx
.fn40_check_first:
    ; Ensure curr_cluster is allocated
    mov ax, [si + 4]
    cmp ax, 2
    jae .fn40_have_cl
    call alloc_free_cluster
    jc .fn40_sync
    mov [si + 2], ax            ; first_cluster
    mov [si + 4], ax            ; curr_cluster

.fn40_have_cl:
    ; Read existing cluster into TMP_SEG (safe for partial writes)
    mov word [tmp_cache_cl], 0
    push ax
    push cx
    call cl_to_lba_cx
    mov dx, TMP_SEG
    call fd_read_sectors
    pop cx
    pop ax
    jc .fn40_sync

    ; offset within cluster = pos_lo & (cluster_bytes - 1)
    push ax
    call get_cluster_bytes
    mov dx, ax
    pop ax
    mov bx, dx
    dec bx
    and bx, [si + 8]
    sub dx, bx
    cmp dx, cx
    jbe .fn40_chk_ok
    mov dx, cx
.fn40_chk_ok:
    ; Copy DX bytes from caller ES:DI to TMP_SEG:BX
    push ax
    push cx
    push si
    push ds
    push es
    push di
    ; src = ES:DI, dst = TMP_SEG:BX
    push es
    pop ds
    mov si, di
    mov ax, TMP_SEG
    mov es, ax
    mov di, bx
    mov cx, dx
    rep movsb
    pop di
    add di, dx
    pop es
    pop ds
    pop si
    pop cx
    pop ax

    ; Write cluster back to disk
    push ax
    push cx
    push dx
    call cl_to_lba_cx
    mov dx, TMP_SEG
    call fd_write_sectors
    pop dx
    pop cx
    pop ax
    jc .fn40_sync

    push bx
    call ftab_slot_word_idx
    add [si + 8], dx            ; pos_lo += dx
    adc word [cs:ftab_pos_hi + bx], 0
    add [read_total], dx
    sub cx, dx
    push ax
    mov ax, [cs:ftab_pos_hi + bx]
    cmp ax, [cs:ftab_size_hi + bx]
    jb .fn40_sz_ok
    ja .fn40_sz_upd
    mov ax, [si + 8]
    cmp ax, [si + 6]
    jbe .fn40_sz_ok
.fn40_sz_upd:
    mov ax, [cs:ftab_pos_hi + bx]
    mov [cs:ftab_size_hi + bx], ax
    mov ax, [si + 8]
    mov [si + 6], ax            ; size = pos (32-bit)
.fn40_sz_ok:
    pop ax
    pop bx
    ; If crossed cluster boundary and more bytes remain, allocate next cluster
    test cx, cx
    jz .fn40_sync
    push ax
    call get_cluster_bytes
    dec ax
    test [si + 8], ax
    pop ax
    jnz .fn40_loop
    push ax
    call next_fat12_cluster
    cmp ax, 2
    jb .fn40_alloc_next
    call is_eoc_cluster
    jc .fn40_alloc_next
    add sp, 2
    mov [si + 4], ax
    jmp .fn40_loop
.fn40_alloc_next:
    call alloc_free_cluster
    pop bx                      ; prev cluster
    jc .fn40_sync
    push ax
    mov dx, ax
    mov ax, bx
    call set_fat12_cluster
    pop ax
    mov [si + 4], ax
    jmp .fn40_loop

.fn40_sync:
    call lseek_cache_inv
    ; Update directory entry first_cluster (+26) and size_lo (+28/+30) for root or subdir
    call ftab_sync_dir_entry
    jc .fn40_ioerr

.fn40_done:
    cmp byte [cs:hdl_drv_switched], 1
    jne .fn40_no_flush
    call flush_dirty_meta
    jc .fn40_ioerr
.fn40_no_flush:
    call restore_hdl_drv
    mov ax, [read_total]
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn40_ioerr:
    call restore_hdl_drv
    mov word [last_err_ax], 0x0005
    mov ax, 0x0005
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret
.fn40_bad:
    mov word [last_err_ax], 0x0006
    mov ax, 0x0006
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn40_con:
    push ax
    push cx
    push si
    mov si, dx
    test cx, cx
    jz .fn40_con_done
.fn40_con_loop:
    lodsb
    call kbd_echo_al
    loop .fn40_con_loop
.fn40_con_done:
    pop si
    pop cx
    pop ax
    mov ax, cx
    call iret_clr_cf
    iret
.fn40_nul_pop:
    mov ax, cx
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn40_nul:
    mov ax, cx
    call iret_clr_cf
    iret

.fn_41:
    ; UNLINK: DS:DX=ASCIIZ name (supports drive prefix & subdirectories)
    push bx
    push dx
    push si
    push di
    push ds
    push es

    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn41_cp:
    lodsb
    stosb
    test al, al
    jz .fn41_cp_done
    loop .fn41_cp
    mov byte [es:di], 0
.fn41_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn41_nf_nr
    call load_fat_and_root
    jc .fn41_nf
    call resolve_sfn_parent_dir
    jc .fn41_nf
    call find_dir_sfn_entry
    jc .fn41_nf
    ; AX=first_cluster, DX=dir_idx, ES:SI -> 32B entry
    push ax
    push dx
    mov byte [es:si], 0xE5      ; mark deleted
    cmp word [cur_op_dir_cl], 0
    jne .fn41_sub_flush
    mov ax, dx
    call mark_or_flush_root_idx
    jmp .fn41_free
.fn41_sub_flush:
    call dir_flush_last_sub
.fn41_free:
    pop dx
    pop ax
    call free_fat12_chain
    call sync_fat_and_root
    call restore_path_drive
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    call iret_clr_cf
    iret
.fn41_nf:
    call restore_path_drive
.fn41_nf_nr:
    mov word [last_err_ax], 0x0002
    mov ax, 0x0002
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    call iret_set_cf
    iret

.fn_56:
    ; RENAME: DS:DX=old name, ES:DI=new name
    push bx
    push dx
    push si
    push di
    push ds
    push es

    ; Copy old name (caller DS:DX) -> sfn_raw_buf
    push es
    push di
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn56_c1:
    lodsb
    stosb
    test al, al
    jz .fn56_c1_done
    loop .fn56_c1
    mov byte [es:di], 0
.fn56_c1_done:
    pop di
    pop es

    ; Copy new name (caller ES:DI) -> new_raw_buf
    push es
    pop ds
    mov si, di
    push cs
    pop es
    mov di, new_raw_buf
    mov cx, 63
.fn56_c2:
    lodsb
    stosb
    test al, al
    jz .fn56_c2_done
    loop .fn56_c2
    mov byte [es:di], 0
.fn56_c2_done:

    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn56_nf_nr
    call load_fat_and_root
    jc .fn56_nf
    call resolve_sfn_parent_dir
    jc .fn56_nf
    call find_dir_sfn_entry
    jc .fn56_nf
    ; Save old dir cluster, old dir idx, and copy 32B entry to ren_ent_buf
    mov ax, [cur_op_dir_cl]
    mov [ren_old_cl], ax
    mov [ren_old_idx], dx
    push ds
    push es
    push es
    pop ds                      ; DS:SI = source 32B entry
    push cs
    pop es
    mov di, ren_ent_buf
    mov cx, 16
    rep movsw
    pop es
    pop ds

    ; Copy new_raw_buf -> sfn_raw_buf and resolve new parent dir + new SFN
    push es
    push cs
    pop es
    mov si, new_raw_buf
    mov di, sfn_raw_buf
    mov cx, 64
    rep movsb
    pop es
    call resolve_sfn_parent_dir
    jc .fn56_nf
    ; cur_op_dir_cl = new dir cluster, sfn_buf = new 11B SFN
    mov ax, [cur_op_dir_cl]
    cmp ax, [ren_old_cl]
    jne .fn56_move

    ; Same directory: overwrite 11B SFN in old entry
    mov bx, [ren_old_idx]
    call dir_read_entry         ; ES:SI -> old entry
    jc .fn56_nf
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    rep movsb
    cmp word [ren_old_cl], 0
    je .fn56_same_root
    call dir_flush_last_sub
    jmp .fn56_ok
.fn56_same_root:
    mov ax, [ren_old_idx]
    call mark_or_flush_root_idx
    call sync_fat_and_root
    jmp .fn56_ok

.fn56_move:
    ; Cross-directory move: allocate slot in new dir, copy 32B with new SFN
    call find_free_dir_slot
    jc .fn56_nf
    ; DX = new_idx, ES:SI -> new slot
    push si
    push es
    mov di, ren_ent_buf
    push ds
    pop es
    mov si, sfn_buf
    mov cx, 11
    rep movsb                   ; write new SFN into ren_ent_buf+0
    pop es
    pop di                      ; ES:DI -> new slot
    mov si, ren_ent_buf
    mov cx, 16
    rep movsw
    cmp word [cur_op_dir_cl], 0
    je .fn56_mv_new_root
    call dir_flush_last_sub
    jmp .fn56_mv_del_old
.fn56_mv_new_root:
    mov ax, dx
    call mark_or_flush_root_idx
    call sync_fat_and_root

.fn56_mv_del_old:
    mov ax, [ren_old_cl]
    mov bx, [ren_old_idx]
    call dir_read_entry
    jc .fn56_nf
    mov byte [es:si], 0xE5
    cmp word [ren_old_cl], 0
    je .fn56_mv_old_root
    call dir_flush_last_sub
    jmp .fn56_ok
.fn56_mv_old_root:
    mov ax, [ren_old_idx]
    call mark_or_flush_root_idx
    call sync_fat_and_root

.fn56_ok:
    call restore_path_drive
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    call iret_clr_cf
    iret
.fn56_nf:
    call restore_path_drive
.fn56_nf_nr:
    mov word [last_err_ax], 0x0002
    mov ax, 0x0002
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    call iret_set_cf
    iret

.fn_42:
    ; LSEEK: AL=origin(0=SET,1=CUR,2=END), BX=handle(5..8), CX:DX=offset
    push bx
    push si
    push ds
    push cs
    pop ds
    cmp bx, 5
    jb .fn42_bad
    cmp bx, FTAB_MAX_HDL
    ja .fn42_bad
    sub bx, 5
    push ax                     ; save origin AL
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax
    pop ax                      ; restore origin AL
    cmp byte [si], 0
    je .fn42_bad

    push ax
    mov al, [si + 1]            ; handle drive (0=A:, 1=B:)
    call switch_to_hdl_drv
    pop ax

    ; Save old 32-bit position and slot index (BX = 0..FTAB_SLOTS-1)
    mov [cs:lseek_slot], bl
    push bx
    call ftab_slot_word_idx
    push ax
    mov ax, [si + 8]
    mov [cs:lseek_old_lo], ax
    mov ax, [cs:ftab_pos_hi + bx]
    mov [cs:lseek_old_hi], ax
    pop ax
    pop bx

    cmp al, 0
    je .fn42_set
    cmp al, 1
    je .fn42_cur
    cmp al, 2
    je .fn42_end
    call restore_hdl_drv
    jmp .fn42_bad
.fn42_set:
    mov ax, dx
    mov dx, cx
    jmp .fn42_apply
.fn42_cur:
    push bx
    call ftab_slot_word_idx
    mov ax, [si + 8]
    add ax, dx
    mov dx, [cs:ftab_pos_hi + bx]
    adc dx, cx
    pop bx
    jmp .fn42_apply
.fn42_end:
    push bx
    call ftab_slot_word_idx
    mov ax, [si + 6]
    add ax, dx
    mov dx, [cs:ftab_size_hi + bx]
    adc dx, cx
    pop bx
.fn42_apply:
    ; Fast path 1: exact same position (e.g. ftell: AX=4201h CX=0 DX=0) -> 0 I/O
    cmp ax, [cs:lseek_old_lo]
    jne .fn42_pos_changed
    cmp dx, [cs:lseek_old_hi]
    je .fn42_fast_ret
.fn42_pos_changed:
    push bx
    call ftab_slot_word_idx
    mov [si + 8], ax            ; new pos_lo
    mov [cs:ftab_pos_hi + bx], dx ; new pos_hi
    pop bx

    ; Fast path 2: seek to EOF hits lseek_eof cache -> 0 I/O
    push ax
    push cx
    push dx
    push bx
    mov cx, dx                  ; CX:AX = new pos
    call ftab_slot_word_idx
    mov dx, [cs:ftab_size_hi + bx]
    cmp ax, [si + 6]
    jne .fn42_not_eof_hit
    cmp cx, dx
    jne .fn42_not_eof_hit
    mov byte [cs:lseek_is_eof], 1
    mov bl, [cs:cur_drive]
    cmp bl, [cs:lseek_eof_drv]
    jne .fn42_not_eof_hit
    mov bl, [cs:lseek_slot]
    cmp bl, [cs:lseek_eof_slot]
    jne .fn42_not_eof_hit
    cmp ax, [cs:lseek_eof_sz_lo]
    jne .fn42_not_eof_hit
    cmp cx, [cs:lseek_eof_sz_hi]
    jne .fn42_not_eof_hit
    ; Cache hit for EOF cluster!
    ; Save old_pos into lseek_prev before switching curr_cluster to EOF
    mov ax, [si + 4]
    cmp ax, 2
    jb .fn42_eof_set_cl
    call is_eoc_cluster
    jc .fn42_eof_set_cl
    push ax
    call get_cluster_bytes
    mov bx, ax
    mov ax, [cs:lseek_old_lo]
    mov dx, [cs:lseek_old_hi]
    call div_u32_u16
    mov [cs:lseek_prev_step_lo], ax
    mov [cs:lseek_prev_step_hi], dx
    pop ax
    mov [cs:lseek_prev_cl], ax
    mov bl, [cs:cur_drive]
    mov [cs:lseek_prev_drv], bl
    mov bl, [cs:lseek_slot]
    mov [cs:lseek_prev_slot], bl
.fn42_eof_set_cl:
    mov ax, [cs:lseek_eof_cl]
    mov [si + 4], ax
    pop bx
    pop dx
    pop cx
    pop ax
    jmp .fn42_fast_ret
.fn42_not_eof_hit:
    mov byte [cs:lseek_is_eof], 0
    cmp ax, [si + 6]
    jne .fn42_chk_steps
    cmp cx, dx
    jne .fn42_chk_steps
    mov byte [cs:lseek_is_eof], 1
.fn42_chk_steps:
    call get_cluster_bytes
    mov bx, ax                  ; BX = cluster bytes (1024 on 2HD FDD, 512*spc on HDD)
    ; Compute old_step into lseek_old_step_hi:lo
    mov ax, [cs:lseek_old_lo]
    mov dx, [cs:lseek_old_hi]
    call div_u32_u16
    mov [cs:lseek_old_step_lo], ax
    mov [cs:lseek_old_step_hi], dx
    ; Save old (drv, slot, old_step, old_curr_cl) into lseek_prev if valid non-EOC
    mov ax, [si + 4]
    cmp ax, 2
    jb .fn42_no_save_prev
    call is_eoc_cluster
    jc .fn42_no_save_prev
    mov [cs:lseek_prev_cl], ax
    mov ax, [cs:lseek_old_step_lo]
    mov [cs:lseek_prev_step_lo], ax
    mov ax, [cs:lseek_old_step_hi]
    mov [cs:lseek_prev_step_hi], ax
    mov al, [cs:cur_drive]
    mov [cs:lseek_prev_drv], al
    mov al, [cs:lseek_slot]
    mov [cs:lseek_prev_slot], al
.fn42_no_save_prev:
    ; Compute new_step = new_pos / cluster_bytes
    push bx
    call ftab_slot_word_idx
    mov dx, [cs:ftab_pos_hi + bx]
    pop bx
    mov ax, [si + 8]
    call div_u32_u16            ; DX:AX = new cluster step
    ; Fast path 3: new_step == 0 -> first_cluster (0 I/O)
    mov cx, ax
    or cx, dx
    jnz .fn42_chk_same_step
    mov ax, [si + 2]
    jmp .fn42_cl_done
.fn42_chk_same_step:
    ; Fast path 4: new_step == old_step and curr_cluster valid non-EOC -> keep curr_cluster (0 I/O)
    mov cx, ax                  ; CX = new_step_lo, DX = new_step_hi
    cmp cx, [cs:lseek_old_step_lo]
    jne .fn42_chk_prev_cache
    cmp dx, [cs:lseek_old_step_hi]
    jne .fn42_chk_prev_cache
    mov ax, [si + 4]
    cmp ax, 2
    jb .fn42_chk_prev_cache
    call is_eoc_cluster
    jc .fn42_chk_prev_cache
    jmp .fn42_cl_done
.fn42_chk_prev_cache:
    ; Fast path 5: new_step hits lseek_prev cache (0 I/O)
    mov al, [cs:cur_drive]
    cmp al, [cs:lseek_prev_drv]
    jne .fn42_chk_fwd
    mov al, [cs:lseek_slot]
    cmp al, [cs:lseek_prev_slot]
    jne .fn42_chk_fwd
    cmp cx, [cs:lseek_prev_step_lo]
    jne .fn42_chk_fwd
    cmp dx, [cs:lseek_prev_step_hi]
    jne .fn42_chk_fwd
    mov ax, [cs:lseek_prev_cl]
    jmp .fn42_cl_done
.fn42_chk_fwd:
    ; Fast path 6: forward seek from valid non-EOC curr_cluster (delta steps only)
    mov bx, [si + 4]
    cmp bx, 2
    jb .fn42_walk_from_first
    mov ax, bx
    call is_eoc_cluster
    jc .fn42_walk_from_first
    cmp dx, [cs:lseek_old_step_hi]
    jb .fn42_walk_from_first
    ja .fn42_walk_from_first
    cmp cx, [cs:lseek_old_step_lo]
    jbe .fn42_walk_from_first
    sub cx, [cs:lseek_old_step_lo]
    mov ax, bx
    jmp .fn42_do_walk
.fn42_walk_from_first:
    mov ax, [si + 2]            ; first_cluster
.fn42_do_walk:
    test cx, cx
    jz .fn42_cl_done
    push ax
    push cx
    call load_fat_and_root
    pop cx
    pop ax
.fn42_step:
    call next_fat12_cluster
    loop .fn42_step
.fn42_cl_done:
    mov [si + 4], ax
    ; Save EOF cluster cache if new_pos == size
    cmp byte [cs:lseek_is_eof], 1
    jne .fn42_no_save_eof
    mov [cs:lseek_eof_cl], ax
    mov al, [cs:cur_drive]
    mov [cs:lseek_eof_drv], al
    mov al, [cs:lseek_slot]
    mov [cs:lseek_eof_slot], al
    push bx
    call ftab_slot_word_idx
    mov ax, [si + 6]
    mov [cs:lseek_eof_sz_lo], ax
    mov ax, [cs:ftab_size_hi + bx]
    mov [cs:lseek_eof_sz_hi], ax
    pop bx
.fn42_no_save_eof:
    pop bx
    pop dx
    pop cx
    pop ax
.fn42_fast_ret:
    call restore_hdl_drv
    ; DX:AX = new 32-bit position
    pop ds
    pop si
    pop bx
    call iret_clr_cf
    iret
.fn42_bad:
    mov word [last_err_ax], 0x0006
    mov ax, 0x0006
    pop ds
    pop si
    pop bx
    call iret_set_cf
    iret

.fn_44:
    ; IOCTL (AL=00h/01h/06h/07h/08h/09h/0Ah/0Bh/0Dh, SPEC-0040)
    cmp al, 0x00
    je .fn44_get_info
    cmp al, 0x01
    je .fn44_set_info
    cmp al, 0x06
    je .fn44_in_stat
    cmp al, 0x07
    je .fn44_out_stat
    cmp al, 0x08
    je .fn44_removable
    cmp al, 0x09
    je .fn44_remote
    cmp al, 0x0A
    je .fn44_hdl_remote
    cmp al, 0x0B
    je .fn44_share_retry
    cmp al, 0x0D
    je .fn44_generic_blk
    call iret_clr_cf
    iret
.fn44_get_info:
    cmp bx, 4
    ja .fn44_disk
    mov dl, [cs:con_dev_info]   ; default 0x83 (CON), updated by 4401h
    xor dh, dh
    call iret_clr_cf
    iret
.fn44_set_info:
    cmp bx, 4
    ja .fn44_badfn
    mov [cs:con_dev_info], dl
    call iret_clr_cf
    iret
.fn44_hdl_remote:
    cmp bx, FTAB_MAX_HDL
    ja .fn44_badhdl
    xor dx, dx                  ; local handle
    call iret_clr_cf
    iret
.fn44_share_retry:
    call iret_clr_cf
    iret
.fn44_generic_blk:
    cmp cl, 0x60                ; Get Device Parameters
    jne .fn44_badfn
    mov al, [cs:cur_drive]
    test bl, bl
    jz .fn44_gb_chk
    cmp bl, [cs:num_drives]
    ja .fn44_baddrv
    mov al, bl
    dec al
.fn44_gb_chk:
    push bx
    push di
    mov di, dx                  ; DS:DI = parameter block
    call get_hdd_state_for_al
    jc .fn44_gb_fdd
    ; HDD BPB at +07h (CS:SI -> hdd_state_0 or hdd_state_1)
    mov word [di + 0x07], 512
    mov al, [cs:si + 1]         ; disk_spc
    mov [di + 0x09], al
    mov ax, [cs:si + 6]         ; disk_fat_lba
    mov [di + 0x0A], ax
    mov byte [di + 0x0C], 2
    mov ax, [cs:si + 14]        ; disk_root_secs
    push cx
    mov cl, 4
    shl ax, cl
    pop cx
    mov [di + 0x0D], ax
    mov byte [di + 0x11], 0xF8
    mov ax, [cs:si + 10]        ; disk_fat_secs
    mov [di + 0x12], ax
    jmp .fn44_gb_done
.fn44_gb_fdd:
    ; 2HD FDD BPB at +07h
    mov word [di + 0x07], 1024
    mov byte [di + 0x09], 1
    mov word [di + 0x0A], 1
    mov byte [di + 0x0C], 2
    mov word [di + 0x0D], 192
    mov byte [di + 0x11], 0xFE
    mov word [di + 0x12], 2
.fn44_gb_done:
    pop di
    pop bx
    call iret_clr_cf
    iret
.fn44_badfn:
    mov word [cs:last_err_ax], 0x0001
    mov ax, 0x0001
    call iret_set_cf
    iret
.fn44_badhdl:
    mov word [cs:last_err_ax], 0x0006
    mov ax, 0x0006
    call iret_set_cf
    iret
.fn44_disk:
    xor dx, dx                  ; disk file
    call iret_clr_cf
    iret
.fn44_in_stat:
    cmp bx, 4
    ja .fn44_ready
    call kbd_poll
    jz .fn44_not_ready
.fn44_ready:
    mov al, 0xFF
    call iret_clr_cf
    iret
.fn44_not_ready:
    xor al, al
    call iret_clr_cf
    iret
.fn44_out_stat:
    mov al, 0xFF
    call iret_clr_cf
    iret
.fn44_removable:
    mov al, [cs:cur_drive]
    test bl, bl
    jz .fn44_rem_chk
    cmp bl, [cs:num_drives]
    ja .fn44_baddrv
    mov al, bl
    dec al
.fn44_rem_chk:
    call get_hdd_state_for_al
    jc .fn44_is_rem
    mov ax, 0x0001              ; fixed disk (HDD)
    call iret_clr_cf
    iret
.fn44_is_rem:
    xor ax, ax                  ; removable (FDD)
    call iret_clr_cf
    iret
.fn44_remote:
    test bl, bl
    jz .fn44_loc
    cmp bl, [cs:num_drives]
    ja .fn44_baddrv
.fn44_loc:
    xor dx, dx                  ; local drive
    call iret_clr_cf
    iret
.fn44_baddrv:
    mov word [cs:last_err_ax], 0x000F
    mov ax, 0x000F
    call iret_set_cf
    iret

.fn_1f:
    ; Get Default DPB -> AL=00h, DS:BX -> DPB (SPEC-0045)
    push cs
    pop ds
    mov al, [cur_drive]
    jmp .fn32_select

.fn_32:
    ; Get Drive DPB: DL (0=def, 1=A:, 2=B:, 3=C: if HDD) -> AL=00h, DS:BX -> DPB
    push cs
    pop ds
    mov al, [cur_drive]
    test dl, dl
    jz .fn32_select
    cmp dl, [num_drives]
    ja .fn32_bad
    mov al, dl
    dec al
.fn32_select:
    call get_hdd_state_for_al
    jnc .fn32_hdd
    test al, al
    jnz .fn32_b
    jmp .fn32_a_fdd
.fn32_hdd:
    ; Sync HDD fields from CS:SI into dpb_a (unit 0) or dpb_b (unit 1)
    push ax
    push cx
    push dx
    push di
    mov di, dpb_a
    cmp si, hdd_state_1
    jne .fn32_have_dpb
    mov di, dpb_b
.fn32_have_dpb:
    mov word [di + 0x02], 512
    mov al, [si + 1]            ; disk_spc
    dec al
    mov [di + 0x04], al
    xor cl, cl
    mov al, [si + 1]
.fn32_shl:
    cmp al, 1
    jbe .fn32_shl_ok
    shr al, 1
    inc cl
    jmp .fn32_shl
.fn32_shl_ok:
    mov [di + 0x05], cl
    mov ax, [si + 6]            ; disk_fat_lba
    mov [di + 0x06], ax
    mov byte [di + 0x08], 2
    mov ax, [si + 14]           ; disk_root_secs
    mov cl, 4
    shl ax, cl
    mov [di + 0x09], ax
    mov ax, [si + 16]           ; disk_data_lba
    mov [di + 0x0B], ax
    mov ax, [si + 18]           ; disk_max_cl
    dec ax
    mov [di + 0x0D], ax
    mov ax, [si + 10]           ; disk_fat_secs
    mov [di + 0x0F], al
    mov ax, [si + 12]           ; disk_root_lba
    mov [di + 0x10], ax
    mov byte [di + 0x17], 0xF8
    mov bx, di
    pop di
    pop dx
    pop cx
    pop ax
    xor al, al
    iret
.fn32_a_fdd:
    mov bx, dpb_a
    xor al, al
    iret
.fn32_b:
    mov bx, dpb_b
    xor al, al
    iret
.fn32_bad:
    mov al, 0xFF
    iret

.fn_53:
    ; Translate BPB (DS:SI) -> DPB (ES:BP) (SPEC-0045)
    push ax
    push bx
    push cx
    push dx
    ; bps (+02)
    mov ax, [si + 0x00]
    mov [es:bp + 0x02], ax
    ; spc -> max_sec_in_cl (+04), shift (+05)
    mov al, [si + 0x02]
    mov bl, al
    dec al
    mov [es:bp + 0x04], al
    xor cl, cl
.fn53_shl:
    cmp bl, 1
    jbe .fn53_shl_ok
    shr bl, 1
    inc cl
    jmp .fn53_shl
.fn53_shl_ok:
    mov [es:bp + 0x05], cl
    ; reserved sectors (+06)
    mov ax, [si + 0x03]
    mov [es:bp + 0x06], ax
    ; nfats (+08)
    mov al, [si + 0x05]
    mov [es:bp + 0x08], al
    ; root entries (+09)
    mov ax, [si + 0x06]
    mov [es:bp + 0x09], ax
    ; spf (+0F)
    mov ax, [si + 0x0B]
    mov [es:bp + 0x0F], al
    ; first_root (+10) = res + nfats * spf
    xor bh, bh
    mov bl, [si + 0x05]
    mul bx
    add ax, [si + 0x03]
    mov [es:bp + 0x10], ax
    ; first_data (+0B) = first_root + (root_ent * 32 + bps - 1) / bps
    push ax
    mov ax, [si + 0x06]
    mov bx, 32
    mul bx
    add ax, [si + 0x00]
    dec ax
    mov bx, [si + 0x00]
    xor dx, dx
    test bx, bx
    jz .fn53_nodiv
    div bx
.fn53_nodiv:
    pop bx
    add ax, bx
    mov [es:bp + 0x0B], ax
    ; media ID (+17)
    mov al, [si + 0x0A]
    mov [es:bp + 0x17], al
    ; next_dpb (+19) = FFFF:FFFF
    mov word [es:bp + 0x19], 0xFFFF
    mov word [es:bp + 0x1B], 0xFFFF
    pop dx
    pop cx
    pop bx
    pop ax
    iret

.fn_52:
    ; Get List of Lists (SYSVARS) -> ES:BX = CS:sysvars_tbl (SPEC-0041)
    push cs
    pop es
    mov bx, sysvars_tbl
    iret

.fn_50:
    mov [cs:cur_psp], bx
    iret

.fn_0f:
    ; FCB Open: DS:DX = FCB -> AL=00h found / FFh not found (SPEC-0052)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call fcb_open_impl
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret

.fn_10:
    ; FCB Close / minimal OK
    xor al, al
    iret

.fn_11_12:
    ; FCB FindFirst (AH=11h) / FindNext (AH=12h), normal + extended FFh (SPEC-0052)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call fcb_find_impl
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret

.fn_fcb_eof:
    ; FCB Read (minimal: EOF)
    mov al, 0x01
    iret

.fn_13:
    ; FCB Delete
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call fcb_delete_impl
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret

.fn_16:
    ; FCB Create
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call fcb_create_impl
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret

.fn_17:
    ; FCB Rename
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call fcb_rename_impl
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret

.fn_23:
    ; FCB Get File Size
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    call fcb_filesize_impl
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret

.fn_29:
    ; FCB Parse Filename: DS:SI = str, ES:DI = FCB, AL = flags
    call fcb_parse_impl
    iret

.fn_26:
    ; Create New PSP at segment DX (SPEC-0046)
    push ax
    push cx
    push si
    push di
    push ds
    push es
    mov ax, [cs:cur_psp]
    mov ds, ax
    mov es, dx
    xor si, si
    xor di, di
    mov cx, 128
    rep movsw                   ; copy 256 bytes from cur_psp:0000 -> DX:0000
    ; Set INT 20h opcode at +00h
    mov word [es:0x0000], 0x20CD
    ; Save IVT INT 22h/23h/24h vectors at +0Ah..+15h
    xor ax, ax
    mov ds, ax
    mov si, 0x0088
    mov di, 0x000A
    mov cx, 6
    rep movsw
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop ax
    iret

.fn_55:
    ; Create Child PSP at segment DX, mem_top=SI (SPEC-0046)
    push ax
    push cx
    push si
    push di
    push ds
    push es
    mov ax, [cs:cur_psp]
    mov ds, ax
    mov es, dx
    push si                     ; save mem_top
    xor si, si
    xor di, di
    mov cx, 128
    rep movsw
    mov word [es:0x0000], 0x20CD
    pop ax                      ; AX = mem_top
    mov [es:0x0002], ax
    mov ax, [cs:cur_psp]
    mov [es:0x0016], ax         ; parent PSP
    xor ax, ax
    mov ds, ax
    mov si, 0x0088
    mov di, 0x000A
    mov cx, 6
    rep movsw
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop ax
    iret

.fn_54:
    mov al, [cs:verify_flag]
    iret

.fn_57:
    ; Get/Set file date/time: AL=00h Get -> CX=time, DX=date; AL=01h Set
    push bx
    push si
    push ds
    push es
    push cs
    pop ds

    cmp bx, 5
    jb .fn57_badhdl
    cmp bx, FTAB_MAX_HDL
    ja .fn57_badhdl
    cmp al, 0x01
    ja .fn57_badfn

    push ax                     ; save AL (0 or 1)
    sub bx, 5
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax
    pop ax
    cmp byte [si], 0
    je .fn57_badhdl
    mov bx, [si + 10]           ; dir_idx

    push ax
    mov al, [si + 1]            ; handle drive
    call switch_to_hdl_drv
    call load_fat_and_root
    pop ax
    jc .fn57_ioerr

    push ax                     ; save AL
    push si
    xor ax, ax
    call dir_read_entry         ; ES:SI -> dir entry (root 0..disk_root_entries-1)
    mov bx, si
    pop si
    pop ax
    jc .fn57_badhdl

    test al, al
    jnz .fn57_set
    ; Get: CX = time (+22), DX = date (+24)
    mov cx, [es:bx + 22]
    mov dx, [es:bx + 24]
    call restore_hdl_drv
    pop es
    pop ds
    pop si
    pop bx
    call iret_clr_cf
    iret
.fn57_set:
    mov [es:bx + 22], cx
    mov [es:bx + 24], dx
    mov ax, [si + 10]
    call mark_or_flush_root_idx
    cmp byte [cs:hdl_drv_switched], 1
    jne .fn57_no_flush
    call flush_dirty_meta
    jc .fn57_ioerr
.fn57_no_flush:
    call restore_hdl_drv
    pop es
    pop ds
    pop si
    pop bx
    call iret_clr_cf
    iret
.fn57_ioerr:
    call restore_hdl_drv
    mov word [last_err_ax], 0x0005
    mov ax, 0x0005
    jmp .fn57_err
.fn57_badhdl:
    mov word [last_err_ax], 0x0006
    mov ax, 0x0006
    jmp .fn57_err
.fn57_badfn:
    mov word [last_err_ax], 0x0001
    mov ax, 0x0001
.fn57_err:
    pop es
    pop ds
    pop si
    pop bx
    call iret_set_cf
    iret

.fn_58:
    cmp al, 0x00
    je .fn58_get
    cmp al, 0x01
    je .fn58_set
    mov ax, 0x0001
    call iret_set_cf
    iret
.fn58_get:
    mov ax, [cs:alloc_strat]
    call iret_clr_cf
    iret
.fn58_set:
    mov [cs:alloc_strat], bx
    call iret_clr_cf
    iret

.fn_59:
    mov ax, [cs:last_err_ax]
    cmp ax, 0x0002
    je .fn59_nf
    cmp ax, 0x0003
    je .fn59_nf
    cmp ax, 0x000F
    je .fn59_nf
    cmp ax, 0x0005
    je .fn59_acc
    cmp ax, 0x0050
    je .fn59_exists
    cmp ax, 0x0004
    je .fn59_res
    cmp ax, 0x0006
    je .fn59_res
    cmp ax, 0x0008
    je .fn59_res
    mov bh, 0x01
    mov bl, 0x01
    mov ch, 0x01
    iret
.fn59_nf:
    mov bh, 0x08                ; not found
    mov bl, 0x03                ; user action
    mov ch, 0x02                ; block device
    iret
.fn59_acc:
    mov bh, 0x0A                ; authorization / access
    mov bl, 0x03
    mov ch, 0x02
    iret
.fn59_exists:
    mov bh, 0x0C                ; already exists
    mov bl, 0x03
    mov ch, 0x02
    iret
.fn59_res:
    mov bh, 0x01                ; out of resource
    mov bl, 0x04                ; immediate clean exit
    mov ch, 0x01
    iret

.fn_5d:
    ; Server Function Call (AL=06h Get SDA minimal ptr, SPEC-0048)
    cmp al, 0x06
    jne .fn5x_unsup
    push cs
    pop ds
    mov si, indos_flag
    xor cx, cx
    xor dx, dx
    call iret_clr_cf
    iret

.fn_5e:
    ; Network (AL=00h Get Machine Name, SPEC-0048)
    cmp al, 0x00
    jne .fn5x_unsup
    push cx
    push si
    push di
    push ds
    push es
    push ds
    pop es
    mov di, dx
    push cs
    pop ds
    mov si, net_machine_name
    mov cx, 16
    rep movsb
    pop es
    pop ds
    pop di
    pop si
    pop cx
    mov ch, 1                   ; valid
    mov cl, 0                   ; NETBIOS number
    call iret_clr_cf
    iret

.fn5x_unsup:
    mov word [cs:last_err_ax], 0x0001
    mov ax, 0x0001
    call iret_set_cf
    iret

.fn_60:
    ; TRUENAME: DS:SI = ASCIIZ input, ES:DI = 128B output buffer (SPEC-0037)
    push bx
    push cx
    push dx
    push si
    push di
    push ds

    ; Copy caller DS:SI into CS:tn_src_buf (up to 127 bytes)
    push es
    push di
    push cs
    pop es
    mov di, tn_src_buf
    mov cx, 127
.fn60_cp:
    lodsb
    stosb
    test al, al
    jz .fn60_cp_done
    loop .fn60_cp
    mov byte [es:di], 0
.fn60_cp_done:
    pop di                      ; restore caller DI
    pop es                      ; restore caller ES
    push cs
    pop ds

    ; Determine drive (0=A:, 1=B:)
    mov si, tn_src_buf
    mov al, [cur_drive]
    cmp byte [si + 1], ':'
    jne .fn60_drv_ok
    mov al, [si]
    cmp al, 'a'
    jb .fn60_du
    cmp al, 'z'
    ja .fn60_du
    sub al, 32
.fn60_du:
    sub al, 'A'
    cmp al, [cs:num_drives]
    jae .fn60_baddrv
    add si, 2
.fn60_drv_ok:
    ; Write "X:\" into ES:DI and keep root floor in BX
    mov dl, al                  ; DL = target drive (0 or 1)
    add al, 'A'
    stosb
    mov al, ':'
    stosb
    mov al, '\'
    stosb
    mov bx, di                  ; BX = floor just past "X:\"

    ; If path is relative (doesn't start with '\' or '/'), seed from cwd_paths[DL]
    mov al, [si]
    cmp al, '\'
    je .fn60_seg_loop
    cmp al, '/'
    je .fn60_seg_loop
    push si
    mov al, dl
    xor ah, ah
    mov cl, 6
    shl ax, cl
    mov si, cwd_paths
    add si, ax
.fn60_cwd_cp:
    lodsb
    test al, al
    jz .fn60_cwd_done
    cmp al, 'a'
    jb .fn60_cwd_st
    cmp al, 'z'
    ja .fn60_cwd_st
    sub al, 32
.fn60_cwd_st:
    stosb
    jmp .fn60_cwd_cp
.fn60_cwd_done:
    pop si

.fn60_seg_loop:
    ; Skip separators
    mov al, [si]
    test al, al
    jz .fn60_finish
    cmp al, '\'
    je .fn60_skip_sep
    cmp al, '/'
    je .fn60_skip_sep
    jmp .fn60_read_seg
.fn60_skip_sep:
    inc si
    jmp .fn60_seg_loop

.fn60_read_seg:
    ; Copy segment into tn_seg_buf (uppercase ASCII, DBCS trail safe)
    push di
    push es
    push cs
    pop es
    mov di, tn_seg_buf
    mov cx, 63
.fn60_rseg:
    mov al, [si]
    test al, al
    jz .fn60_rseg_end
    cmp al, '\'
    je .fn60_rseg_end
    cmp al, '/'
    je .fn60_rseg_end
    inc si
    ; DBCS lead byte check (CP932: 81..9F, E0..FC)
    cmp al, 0x81
    jb .fn60_asc
    cmp al, 0x9F
    jbe .fn60_dbcs
    cmp al, 0xE0
    jb .fn60_asc
    cmp al, 0xFC
    ja .fn60_asc
.fn60_dbcs:
    stosb
    dec cx
    jz .fn60_rseg_end
    mov al, [si]
    test al, al
    jz .fn60_rseg_end
    inc si
    stosb
    loop .fn60_rseg
    jmp .fn60_rseg_end
.fn60_asc:
    cmp al, 'a'
    jb .fn60_asc_st
    cmp al, 'z'
    ja .fn60_asc_st
    sub al, 32
.fn60_asc_st:
    stosb
    loop .fn60_rseg
.fn60_rseg_end:
    mov byte [es:di], 0
    pop es
    pop di

    ; Check "." and ".."
    cmp byte [tn_seg_buf], '.'
    jne .fn60_append
    cmp byte [tn_seg_buf + 1], 0
    je .fn60_seg_loop
    cmp byte [tn_seg_buf + 1], '.'
    jne .fn60_append
    cmp byte [tn_seg_buf + 2], 0
    jne .fn60_append
    ; Pop previous segment (never below BX)
.fn60_pop:
    cmp di, bx
    jbe .fn60_seg_loop
    dec di
    cmp byte [es:di], '\'
    je .fn60_seg_loop
    jmp .fn60_pop

.fn60_append:
    cmp di, bx
    je .fn60_app_cp
    cmp byte [es:di - 1], '\'
    je .fn60_app_cp
    mov al, '\'
    stosb
.fn60_app_cp:
    push si
    mov si, tn_seg_buf
.fn60_app_l:
    lodsb
    test al, al
    jz .fn60_app_done
    stosb
    jmp .fn60_app_l
.fn60_app_done:
    pop si
    jmp .fn60_seg_loop

.fn60_finish:
    ; Trim trailing '\' unless at root floor BX
    cmp di, bx
    jbe .fn60_nul
    cmp byte [es:di - 1], '\'
    jne .fn60_nul
    dec di
.fn60_nul:
    mov byte [es:di], 0
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret

.fn60_baddrv:
    mov word [last_err_ax], 0x000F
    mov ax, 0x000F
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_62:
    mov bx, [cs:cur_psp]
    iret

.fn_67:
    ; Set Handle Count: BX <= FTAB_MAX_HDL (20) -> CF=0, else CF=1 AX=0004h (SPEC-0044)
    cmp bx, FTAB_MAX_HDL
    ja .fn67_too_many
    call iret_clr_cf
    iret
.fn67_too_many:
    mov word [cs:last_err_ax], 0x0004
    mov ax, 0x0004
    call iret_set_cf
    iret

.fn_68:
    ; Commit file (FFLUSH): validate handle 5..8
    push bx
    push ds
    push cs
    pop ds
    cmp bx, 5
    jb .fn68_ok
    cmp bx, FTAB_MAX_HDL
    ja .fn68_bad
    sub bx, 5
    mov al, 12
    mul bl
    mov bx, ftab
    add bx, ax
    cmp byte [bx], 0
    je .fn68_bad
    mov al, [bx + 1]            ; handle drive (0=A:, 1=B:)
    call switch_to_hdl_drv
    call flush_dirty_meta
    call restore_hdl_drv
    pop ds
    pop bx
    call iret_clr_cf
    iret
.fn68_ok:
    call flush_dirty_meta
    pop ds
    pop bx
    call iret_clr_cf
    iret
.fn68_bad:
    mov word [last_err_ax], 0x0006
    mov ax, 0x0006
    pop ds
    pop bx
    call iret_set_cf
    iret

; INT 21h AH=71h: VFAT / LFN API (SPEC-0015)
.fn_71:
    cmp al, 0xA0
    je .fn_71a0
    cmp al, 0xA1
    je .fn_71a1
    cmp al, 0xA6
    je .fn_71a6
    cmp al, 0xA7
    je .fn_71a7
    cmp al, 0x4E
    je .fn_714e
    cmp al, 0x4F
    je .fn_714f
    cmp al, 0x47
    je .fn_47
    cmp al, 0x39
    je .fn_39
    cmp al, 0x3A
    je .fn_3a
    cmp al, 0x3B
    je .fn_713b
    cmp al, 0x41
    je .fn_7141
    cmp al, 0x43
    je .fn_7143
    cmp al, 0x56
    je .fn_56
    cmp al, 0x60
    je .fn_60
    cmp al, 0x6C
    je .fn_716c
    ; Unsupported LFN subfunction -> AX=7100h, CF=1
    mov ax, 0x7100
    call iret_set_cf
    iret

.fn_7141:
    ; LFN UNLINK: try VFAT multi-entry delete first, else fall back to SFN AH=41h
    call lfn_try_delete
    jc .fn_41
    xor ax, ax
    call iret_clr_cf
    iret

.fn_716c:
    ; LFN Extended Open/Create: DS:SI=path, DX=action (01h/10h/11h/12h), CX=attr
    ; Try VFAT multi-entry LFN path first (returns ZF=1 if name > 8.3 and handled)
    call lfn_try_open_create
    jnz .fn716c_sfn
    jc .fn716c_lfn_err
    call iret_clr_cf
    iret
.fn716c_lfn_err:
    call iret_set_cf
    iret
.fn716c_sfn:
    push dx
    push si
    push bx
    mov ax, dx                  ; save action in AX
    mov dx, si                  ; DS:DX = ASCIIZ path
    cmp ax, 0x0001
    je .lfn6c_open_only
    cmp ax, 0x0010
    je .lfn6c_creat_new
    cmp ax, 0x0012
    je .lfn6c_creat_trunc
    cmp ax, 0x0011
    je .lfn6c_open_or_creat
    pop bx
    pop si
    pop dx
    mov ax, 0x7100
    call iret_set_cf
    iret
.lfn6c_open_only:
    mov ax, 0x3D00
    int 0x21
    jc .lfn6c_err
    mov cx, 1
    jmp .lfn6c_ok
.lfn6c_creat_new:
    mov ah, 0x5B
    int 0x21
    jc .lfn6c_err
    mov cx, 2
    jmp .lfn6c_ok
.lfn6c_open_or_creat:
    mov ax, 0x3D00
    int 0x21
    jc .lfn6c_ooc_creat
    mov cx, 1
    jmp .lfn6c_ok
.lfn6c_ooc_creat:
    mov ah, 0x3C
    int 0x21
    jc .lfn6c_err
    mov cx, 2
    jmp .lfn6c_ok
.lfn6c_creat_trunc:
    ; Probe existence first so CX=3 (replaced) vs CX=2 (created)
    push cx
    mov ax, 0x3D00
    int 0x21
    mov bx, 2                   ; action_taken = created
    jc .lfn6c_ct_go
    push bx
    mov bx, ax
    mov ah, 0x3E
    int 0x21
    pop bx
    mov bx, 3                   ; action_taken = replaced
.lfn6c_ct_go:
    pop cx
    push bx
    mov ah, 0x3C
    int 0x21
    pop cx                      ; CX = action_taken (2 or 3)
    jc .lfn6c_err
.lfn6c_ok:
    pop bx
    pop si
    pop dx
    call iret_clr_cf
    iret
.lfn6c_err:
    pop bx
    pop si
    pop dx
    call iret_set_cf
    iret

.fn_713b:
    ; LFN CHDIR -> share full CWD handler with AH=3Bh (SPEC-0036)
    jmp .fn_3b

.fn_7143:
    ; LFN Get/Set File Attributes (BL=00h get, BL=01h set)
    cmp bl, 0x00
    je .fn_7143_get
    cmp bl, 0x01
    je .fn_7143_set
    mov ax, 0x7100
    call iret_set_cf
    iret
.fn_7143_get:
    mov al, 0x00
    jmp .fn_43
.fn_7143_set:
    mov al, 0x01
    jmp .fn_43

.fn_71a6:
    ; LFN Get File Info by Handle: BX=handle (0..FTAB_MAX_HDL), DS:DX=52-byte buffer
    cmp bx, FTAB_MAX_HDL
    ja .fn_71a6_bad
    push bx
    push cx
    push si
    push di
    push es
    push ds
    pop es                      ; ES:DI = caller DS:DX
    mov di, dx
    push di
    mov cx, 26                  ; 52 bytes
    xor ax, ax
    cld
    rep stosw
    pop di
    cmp bx, 5
    jb .fn_71a6_con
    push ds
    push cs
    pop ds
    sub bx, 5
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax
    cmp byte [si], 0
    je .fn_71a6_bad_popds
    mov ax, [si + 6]            ; size_lo
    pop ds
    mov word [es:di + 0x00], 0x0020
    mov word [es:di + 0x20], 0x5678
    mov word [es:di + 0x22], 0x1234
    mov [es:di + 0x24], ax
    mov word [es:di + 0x2C], 1
    jmp .fn_71a6_ok
.fn_71a6_con:
    mov word [es:di + 0x00], 0x0080
    mov word [es:di + 0x2C], 1
.fn_71a6_ok:
    pop es
    pop di
    pop si
    pop cx
    pop bx
    xor ax, ax
    call iret_clr_cf
    iret
.fn_71a6_bad_popds:
    pop ds
    pop es
    pop di
    pop si
    pop cx
    pop bx
.fn_71a6_bad:
    mov word [cs:last_err_ax], 0x0006
    mov ax, 0x0006
    call iret_set_cf
    iret

.fn_71a7:
    ; LFN FileTime <-> DOS Date/Time minimal stub (BL=00h/01h)
    cmp bl, 0x00
    je .fn_71a7_to_dos
    cmp bl, 0x01
    je .fn_71a7_to_ft
    mov ax, 0x7100
    call iret_set_cf
    iret
.fn_71a7_to_dos:
    xor cx, cx
    mov dx, 0x0021              ; 1980-01-01
    xor ax, ax
    call iret_clr_cf
    iret
.fn_71a7_to_ft:
    push cx
    push di
    xor ax, ax
    mov cx, 4
    cld
    rep stosw
    pop di
    pop cx
    call iret_clr_cf
    iret

.fn_71a0:
    ; Get Volume Information: ES:DI = fsname buf, CX = buf size
    push si
    push di
    push ds
    push cs
    pop ds
    mov si, lfn_fsname
.l71a0_cp:
    lodsb
    test cx, cx
    jz .l71a0_done
    stosb
    dec cx
    test al, al
    jnz .l71a0_cp
.l71a0_done:
    pop ds
    pop di
    pop si
    xor ax, ax
    mov bx, 0x4006              ; LFN supported + case-preserving + case-insensitive
    mov cx, 255                 ; max filename length
    mov dx, 260                 ; max path length
    call iret_clr_cf
    iret

.fn_71a1:
    ; LFN FindClose: BX = search handle (1)
    cmp bx, 1
    jne .l71a1_bad
    mov byte [cs:lfn_sh_open], 0
    xor ax, ax
    call iret_clr_cf
    iret
.l71a1_bad:
    mov ax, 0x0006
    call iret_set_cf
    iret

.fn_714e:
    ; LFN FindFirst: DS:DX=pattern, CX=attr, SI=dt fmt, ES:DI=318B FindData
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Save caller FindData pointer ES:DI
    mov [cs:lfn_fd_off], di
    mov [cs:lfn_fd_seg], es

    ; Copy caller pattern DS:DX -> sfn_raw_buf
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.l714e_cp:
    lodsb
    stosb
    test al, al
    jz .l714e_cp_done
    loop .l714e_cp
    mov byte [es:di], 0
.l714e_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .l714e_none_nr
    mov al, [cur_drive]
    mov [lfn_ff_drive], al
    call strip_path_prefix
    call parse_wild_pat
    mov word [lfn_ff_idx], 0
    mov byte [lfn_active], 0
    mov byte [lfn_sh_open], 1
    call load_fat_and_root
    jc .l714e_none
    call lfn_find_next_match
    jc .l714e_none
    call restore_path_drive
    mov ax, 1                   ; search handle 1
    xor cx, cx
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.l714e_none:
    call restore_path_drive
.l714e_none_nr:
    mov byte [lfn_sh_open], 0
    mov ax, 0x0012
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_714f:
    ; LFN FindNext: BX=handle(1), SI=dt fmt, ES:DI=318B FindData
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    mov [cs:lfn_fd_off], di
    mov [cs:lfn_fd_seg], es
    push cs
    pop ds
    cmp bx, 1
    jne .l714f_none
    cmp byte [lfn_sh_open], 0
    je .l714f_none
    mov al, [cur_drive]
    push ax
    mov al, [lfn_ff_drive]
    mov [cur_drive], al
    call load_fat_and_root
    jc .l714f_pop_none
    call lfn_find_next_match
    jc .l714f_pop_none
    pop ax
    mov [cur_drive], al
    xor ax, ax
    xor cx, cx
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.l714f_pop_none:
    pop ax
    mov [cur_drive], al
.l714f_none:
    mov ax, 0x0012
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_19:
    mov al, [cs:cur_drive]
    iret

.fn_1a:
    ; Set DTA = DS:DX
    mov [cs:dta_off], dx
    mov [cs:dta_seg], ds
    iret

.fn_2f:
    ; Get DTA -> ES:BX
    mov bx, [cs:dta_off]
    mov es, [cs:dta_seg]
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

.fn_37:
    ; Get/Set switch character (AL=00h -> DL='/', AL=00h)
    cmp al, 0x00
    jne .fn_37_err
    mov dl, '/'
    xor al, al
    call iret_clr_cf
    iret
.fn_37_err:
    mov al, 0xFF
    iret

.fn_47:
    ; Get Current Directory: DL=drive (0=default, 1=A:, 2=B:), DS:SI=64B buffer (SPEC-0036)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Save caller DS:SI into ES:DI
    push ds
    pop es
    mov di, si

    push cs
    pop ds
    mov al, dl
    test al, al
    jnz .fn47_explicit
    mov al, [cur_drive]
    jmp .fn47_chk
.fn47_explicit:
    dec al
.fn47_chk:
    cmp al, [num_drives]
    jae .fn47_bad_drv

    ; Source = CS:cwd_paths + al * 64
    xor ah, ah
    mov cl, 6
    shl ax, cl
    mov si, cwd_paths
    add si, ax
.fn47_cp:
    lodsb
    stosb
    test al, al
    jnz .fn47_cp

    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn47_bad_drv:
    mov word [last_err_ax], 0x000F
    mov ax, 0x000F              ; invalid drive
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_43:
    ; Get/Set file attributes (AL=00h Get, AL=01h Set)
    cmp al, 0x00
    je .fn_43_go
    cmp al, 0x01
    jne .fn_43_bad
.fn_43_go:
    push ax
    push bx
    push dx
    push si
    push di
    push ds
    push es

    ; Save AL (0=get, 1=set) and CX (new attr for set)
    mov [cs:fn43_op], al
    mov [cs:fn43_new_attr], cl

    ; Copy caller DS:DX to sfn_raw_buf
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn43_cp:
    lodsb
    stosb
    test al, al
    jz .fn43_cp_done
    loop .fn43_cp
    mov byte [es:di], 0
.fn43_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn43_nf_nr
    call strip_path_prefix
    ; Empty / "." / ".." -> root directory (0x0010)
    cmp byte [si], 0
    je .fn43_dir
    cmp byte [si], '.'
    jne .fn43_file
    cmp byte [si + 1], 0
    je .fn43_dir
.fn43_file:
    mov di, ext_empty
    call parse_sfn_name
    call load_fat_and_root
    jc .fn43_nf
    cmp byte [fn43_op], 1
    je .fn43_set
    call find_root_entry_attr
    jc .fn43_nf
    xor ch, ch
    mov cl, al
    call restore_path_drive
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    pop ax
    call iret_clr_cf
    iret
.fn43_set:
    call find_root_slot_by_sfn
    jc .fn43_nf
    ; AX = root slot index (0..191)
    push es
    mov dx, ROOT_SEG
    mov es, dx
    mov bx, ax
    mov cl, 5
    shl bx, cl
    mov al, [es:bx + 11]
    and al, 0x18                ; preserve dir/volume bits
    mov ah, [fn43_new_attr]
    and ah, 0xE7
    or al, ah
    mov [es:bx + 11], al
    pop es
    call sync_fat_and_root
    call restore_path_drive
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    pop ax
    call iret_clr_cf
    iret
.fn43_dir:
    call restore_path_drive
    mov cx, 0x0010
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    pop ax
    call iret_clr_cf
    iret
.fn43_nf:
    call restore_path_drive
.fn43_nf_nr:
    mov ax, 0x0002
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    add sp, 2
    call iret_set_cf
    iret
.fn_43_bad:
    mov ax, 0x0001
    call iret_set_cf
    iret

; INT 21h AH=5Ah: Create Temporary File (DS:DX = writable path buf, CX = attr)
.fn_5a:
    push bx
    push di
    push si
    mov si, dx
.fn5a_end:
    lodsb
    test al, al
    jnz .fn5a_end
    dec si                      ; SI points to NUL terminator
    ; Insert trailing '\' if buffer is non-empty and last char is not '\', '/', or ':'
    cmp si, dx
    je .fn5a_sep_ok
    mov al, [si - 1]
    cmp al, '\'
    je .fn5a_sep_ok
    cmp al, '/'
    je .fn5a_sep_ok
    cmp al, ':'
    je .fn5a_sep_ok
    mov byte [si], '\'
    inc si
.fn5a_sep_ok:
    mov bx, si                  ; BX = append offset
    mov di, 256                 ; max collision retries
.fn5a_try:
    ; Append "T0000XX0.TMP\0" using tmp_seq
    mov si, bx
    mov byte [si], 'T'
    mov byte [si + 1], '0'
    mov byte [si + 2], '0'
    mov byte [si + 3], '0'
    mov byte [si + 4], '0'
    mov al, [cs:tmp_seq]
    inc byte [cs:tmp_seq]
    mov ah, al
    and al, 0x0F
    add al, 'A'
    mov [si + 5], al
    mov al, ah
    push cx
    mov cl, 4
    shr al, cl
    pop cx
    and al, 0x0F
    add al, 'A'
    mov [si + 6], al
    mov byte [si + 7], '0'
    mov byte [si + 8], '.'
    mov byte [si + 9], 'T'
    mov byte [si + 10], 'M'
    mov byte [si + 11], 'P'
    mov byte [si + 12], 0
    mov ah, 0x5B
    int 0x21
    jnc .fn5a_ok
    cmp ax, 0x0050
    jne .fn5a_err
    dec di
    jnz .fn5a_try
.fn5a_err:
    pop si
    pop di
    pop bx
    call iret_set_cf
    iret
.fn5a_ok:
    pop si
    pop di
    pop bx
    call iret_clr_cf
    iret

.fn_4e:
    ; FindFirst: DS:DX = pattern, CX = attr
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    mov [cs:ff_attr], cx
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn4e_cp:
    lodsb
    stosb
    test al, al
    jz .fn4e_cp_done
    loop .fn4e_cp
    mov byte [es:di], 0
.fn4e_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn4e_none_norestore
    mov al, [cur_drive]
    mov [ff_drive], al
    call load_fat_and_root
    jc .fn4e_none
    call split_dir_and_pat
    cmp byte [has_dir_part], 0
    je .fn4e_use_cwd
    push si
    mov si, dir_part_buf
    call resolve_dir_path
    pop si
    jc .fn4e_none
    mov [ff_dir_cl], ax
    jmp .fn4e_pat
.fn4e_use_cwd:
    call get_cwd_cl_ax
    mov [ff_dir_cl], ax
.fn4e_pat:
    call parse_wild_pat
    mov word [ff_idx], 0
    call find_next_match
    jc .fn4e_none
    call restore_path_drive
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn4e_none:
    call restore_path_drive
.fn4e_none_norestore:
    mov ax, 0x0012              ; no more files
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_4f:
    ; FindNext: restore per-DTA search state from dta_seg:dta_off (+00h..+10h)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    push cs
    pop ds
    push ds
    pop es
    mov ax, [dta_seg]
    mov ds, ax
    mov si, [cs:dta_off]
    mov al, [si + 0x00]
    mov [cs:ff_drive], al
    mov al, [si + 0x0C]
    xor ah, ah
    mov [cs:ff_attr], ax
    mov ax, [si + 0x0D]
    mov [cs:ff_idx], ax
    mov ax, [si + 0x0F]
    mov [cs:ff_dir_cl], ax
    inc si                      ; DS:SI -> DTA+01h (11-byte ff_pat)
    mov di, ff_pat
    mov cx, 11
    cld
    rep movsb
    push cs
    pop ds
    mov al, [cur_drive]
    push ax
    mov al, [ff_drive]
    mov [cur_drive], al
    call load_fat_and_root
    jc .fn4f_pop_none
    call find_next_match
    jc .fn4f_pop_none
    pop ax
    mov [cur_drive], al
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn4f_pop_none:
    pop ax
    mov [cur_drive], al
.fn4f_none:
    mov ax, 0x0012
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_65:
    ; Get Extended Country Info (AL=01h, SPEC-0043)
    cmp al, 0x01
    jne .fn65_bad
    push ax
    push bx
    push si
    push di
    push ds
    push cs
    pop ds
    ; Cap output length CX to 41 bytes
    cmp cx, 41
    jbe .fn65_len_ok
    mov cx, 41
.fn65_len_ok:
    mov [ext_cntry_cp], ax      ; temp save unused
    push cx
    ; Build 41-byte image in ext_cntry_buf
    mov word [ext_cntry_cp_val], 0
    mov ax, [cur_cp]
    mov [ext_cntry_cp_val], ax
    mov si, ext_cntry_buf
    rep movsb
    pop cx
    pop ds
    pop di
    pop si
    pop bx
    pop ax
    call iret_clr_cf
    iret
.fn65_bad:
    mov word [cs:last_err_ax], 0x0001
    mov ax, 0x0001
    call iret_set_cf
    iret

.fn_6601:
    ; Get Global Code Page -> cur_cp (default 932)
    mov bx, [cs:cur_cp]
    mov dx, bx
    call iret_clr_cf
    iret

.fn_6602:
    ; Set Global Code Page (932 or 437)
    cmp bx, 932
    je .fn6602_ok
    cmp bx, 437
    je .fn6602_ok
    mov word [cs:last_err_ax], 0x0001
    mov ax, 0x0001
    call iret_set_cf
    iret
.fn6602_ok:
    mov [cs:cur_cp], bx
    call iret_clr_cf
    iret

.fn_48:
    ; Allocate memory block with 16-byte MCB header ('M'/'Z') at seg-1: BX=paragraphs
    ; Returns AX=user_seg or CF=1, AX=0008h, BX=largest free
    push cx
    push dx
    push si
    push bx
    mov ax, [cs:mcb_next_seg]   ; AX = mcb_seg
    mov cx, ax
    inc cx                      ; CX = user_seg
    jc .fn_48_oom
    mov dx, cx
    add dx, bx                  ; DX = new mcb_next_seg
    jc .fn_48_oom
    cmp dx, [cs:mcb_limit_seg]
    ja .fn_48_oom
    mov [cs:mcb_next_seg], dx
    ; Record (mcb_seg=AX, total_paras=BX+1, state=1) in mcb_alloc_tab (16 * 5 bytes)
    mov si, mcb_alloc_tab
    push cx
    mov cx, 16
.fn_48_rec:
    cmp byte [cs:si + 4], 1
    jne .fn_48_rec_put
    add si, 5
    loop .fn_48_rec
    pop cx
    jmp .fn_48_hdr
.fn_48_rec_put:
    mov [cs:si], ax
    push ax
    mov ax, bx
    inc ax
    mov [cs:si + 2], ax
    pop ax
    mov byte [cs:si + 4], 1
    pop cx
.fn_48_hdr:
    ; Write MCB header at AX (mcb_seg), owner=cur_psp, size=BX
    mov dx, bx
    mov bl, 0x4D                ; 'M'
    cmp [cs:mcb_next_seg], ax
    mov cx, [cs:mcb_limit_seg]
    cmp [cs:mcb_next_seg], cx
    jb .fn_48_sig_ok
    mov bl, 0x5A                ; 'Z'
.fn_48_sig_ok:
    mov cx, [cs:cur_psp]
    call mcb_write_hdr
    call mcb_sync_tail
    inc ax                      ; AX = user_seg (mcb_seg + 1)
    pop bx
    pop si
    pop dx
    pop cx
    call iret_clr_cf
    iret
.fn_48_oom:
    pop bx
    mov bx, [cs:mcb_limit_seg]
    sub bx, [cs:mcb_next_seg]
    test bx, bx
    jz .fn_48_oom_ret
    dec bx                      ; reserve 1 para for MCB header
.fn_48_oom_ret:
    mov ax, 0x0008              ; insufficient memory
    pop si
    pop dx
    pop cx
    call iret_set_cf
    iret

.fn_49:
    ; Free memory block (mark freed + clear owner + cascade tail rewind of mcb_next_seg)
    push bx
    push cx
    push dx
    push si
    mov ax, es
    test ax, ax
    jz .fn_49_done
    ; Clear owner field in MCB header if present
    push es
    dec ax
    mov es, ax
    mov word [es:0x01], 0x0000
    pop es
    ; AX = mcb_seg (= user_seg - 1)
    mov si, mcb_alloc_tab
    mov cx, 16
.fn_49_find:
    cmp byte [cs:si + 4], 1
    jne .fn_49_fnext
    cmp [cs:si], ax
    jne .fn_49_fnext
    mov byte [cs:si + 4], 2     ; mark freed
    jmp .fn_49_rewind
.fn_49_fnext:
    add si, 5
    loop .fn_49_find
    jmp .fn_49_done
.fn_49_rewind:
    mov dx, [cs:mcb_next_seg]
    mov si, mcb_alloc_tab
    mov cx, 16
.fn_49_rscan:
    cmp byte [cs:si + 4], 2
    jne .fn_49_rnext
    mov ax, [cs:si]
    mov bx, [cs:si + 2]
    add ax, bx
    cmp ax, dx
    jne .fn_49_rnext
    mov ax, [cs:si]
    mov [cs:mcb_next_seg], ax
    mov byte [cs:si + 4], 0     ; slot empty
    jmp .fn_49_rewind           ; cascade
.fn_49_rnext:
    add si, 5
    loop .fn_49_rscan
    call mcb_sync_tail
.fn_49_done:
    pop si
    pop dx
    pop cx
    pop bx
    xor ax, ax
    call iret_clr_cf
    iret

.fn_4a:
    ; Resize memory block: ES=block seg, BX=new size in paragraphs
    ; Handles current PSP (cur_psp / PSP_SEG) and mcb_alloc_tab entries (Issue #71).
    push ax
    push cx
    push dx
    push si
    mov ax, es
    cmp ax, [cs:cur_psp]
    je .fn_4a_psp
    cmp ax, PSP_SEG
    je .fn_4a_psp
    ; Search active entries in mcb_alloc_tab (16 * 5 bytes; stored as mcb_seg = ES - 1)
    mov dx, ax
    dec dx                      ; DX = mcb_seg
    mov si, mcb_alloc_tab
    mov cx, 16
.fn_4a_find:
    cmp byte [cs:si + 4], 1
    jne .fn_4a_fnext
    cmp [cs:si], dx
    jne .fn_4a_fnext
    ; Found live allocation: check if at tail (mcb_seg + total_paras == mcb_next_seg)
    mov dx, [cs:si + 2]         ; DX = total_paras (header + user)
    push ax
    mov ax, [cs:si]
    add ax, dx
    cmp ax, [cs:mcb_next_seg]
    pop ax
    je .fn_4a_tail
    ; Non-tail block: cannot grow past adjacent allocation
    dec dx                      ; user paras = total_paras - 1
    cmp bx, dx
    jbe .fn_4a_hdr_upd
    mov bx, dx                  ; BX = max available (current size)
    jmp .fn_4a_err_oom
.fn_4a_tail:
    add ax, bx                  ; AX = ES + new_user_paras = new mcb_next_seg
    jc .fn_4a_oom
    cmp ax, [cs:mcb_limit_seg]
    ja .fn_4a_oom
    mov dx, bx
    inc dx
    mov [cs:si + 2], dx
    mov [cs:mcb_next_seg], ax
    call mcb_sync_tail
    jmp .fn_4a_hdr_upd
.fn_4a_fnext:
    add si, 5
    loop .fn_4a_find
    ; Unknown segment: still reject requests exceeding mcb_limit_seg (e.g. BX=FFFFh)
    add ax, bx
    jc .fn_4a_oom
    cmp ax, [cs:mcb_limit_seg]
    ja .fn_4a_oom
    jmp .fn_4a_ok
.fn_4a_psp:
    add ax, bx
    jc .fn_4a_oom
    cmp ax, [cs:mcb_limit_seg]
    ja .fn_4a_oom
    mov [cs:mcb_next_seg], ax
    call mcb_sync_tail
.fn_4a_hdr_upd:
    ; Update MCB header at (ES - 1):0000h..0004h if ES > 0
    mov ax, es
    test ax, ax
    jz .fn_4a_ok
    push es
    dec ax
    mov es, ax
    mov byte [es:0x00], 0x4D    ; 'M'
    mov dx, es
    inc dx
    add dx, bx
    cmp dx, [cs:mcb_limit_seg]
    jb .fn_4a_sig_ok
    mov byte [es:0x00], 0x5A    ; 'Z'
.fn_4a_sig_ok:
    mov [es:0x03], bx
    pop es
.fn_4a_ok:
    pop si
    pop dx
    pop cx
    pop ax
    call iret_clr_cf
    iret
.fn_4a_oom:
    mov ax, es
    cmp ax, [cs:mcb_limit_seg]
    jae .fn_4a_oom_zero
    mov bx, [cs:mcb_limit_seg]
    sub bx, ax
    jmp .fn_4a_err_oom
.fn_4a_oom_zero:
    xor bx, bx
.fn_4a_err_oom:
    pop si
    pop dx
    pop cx
    pop ax
    mov ax, 0x0008
    call iret_set_cf
    iret

; INT 21h AX=4B00h: Load and Execute child .COM (SPEC-0024)
.fn_4b:
    cmp al, 0x00
    je .fn_4b_exec
    cmp al, 0x01
    je .fn_4b_load_only
    cmp al, 0x03
    je .fn_4b_overlay
    mov ax, 0x0001
    call iret_set_cf
    iret

; AX=4B03h: Load Overlay (DS:DX=ASCIIZ, ES:BX -> load_seg word) (SPEC-0050)
.fn_4b_overlay:
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    mov ax, [es:bx]             ; AX = load_seg
    push ax                     ; save load_seg
    ; Copy filename DS:DX -> sfn_raw_buf
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn4b3_cp:
    lodsb
    stosb
    test al, al
    jz .fn4b3_cp_done
    loop .fn4b3_cp
    mov byte [es:di], 0
.fn4b3_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn4b3_nf_nr
    call load_fat_and_root
    jc .fn4b3_nf
    call resolve_sfn_parent_dir
    jc .fn4b3_nf
    call find_dir_sfn_entry
    jc .fn4b3_nf
    ; AX = first_cluster
    pop dx                      ; DX = load_seg
    call load_chain_to_seg
    call restore_path_drive
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn4b3_nf:
    call restore_path_drive
.fn4b3_nf_nr:
    add sp, 2                   ; discard saved load_seg
    mov word [cs:last_err_ax], 0x0002
    mov ax, 0x0002
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

; AX=4B01h: Load .COM or MZ .EXE without executing (SPEC-0050)
.fn_4b_load_only:
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    push es                     ; save caller param block ES:BX
    push bx
    ; Copy filename DS:DX -> sfn_raw_buf
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn4b1_cp:
    lodsb
    stosb
    test al, al
    jz .fn4b1_cp_done
    loop .fn4b1_cp
    mov byte [es:di], 0
.fn4b1_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn4b1_nf_nr
    call load_fat_and_root
    jc .fn4b1_nf
    call resolve_sfn_parent_dir
    jc .fn4b1_nf
    call find_dir_sfn_entry
    jc .fn4b1_nf
    ; AX = first_cluster; target PSP = mcb_next_seg, image at mcb_next_seg + 0x10
    mov dx, [mcb_next_seg]
    push dx                     ; save child PSP seg
    push ax                     ; save first_cluster
    ; Build minimal 256-byte child PSP at child_psp:0000
    mov es, dx
    xor di, di
    mov cx, 128
    xor ax, ax
    rep stosw
    mov word [es:0x0000], 0x20CD
    mov ax, [mcb_limit_seg]
    mov [es:0x0002], ax
    mov ax, [cur_psp]
    mov [es:0x0016], ax
    ; Copy INT 22h/23h/24h (0000:0088..0093) into child PSP[0Ah..15h]
    push ds
    xor ax, ax
    mov ds, ax
    mov si, 0x0088
    mov di, 0x000A
    mov cx, 6
    cld
    rep movsw
    pop ds
    pop ax                      ; restore first_cluster
    add dx, 0x0010              ; load at child_psp + 0x10
    call load_chain_to_seg
    call restore_path_drive
    pop bx                      ; BX = child PSP seg
    mov [cur_psp], bx           ; active PSP is now the loaded child
    ; Check MZ/ZM header at child_psp + 0x10:0000
    mov ax, bx
    add ax, 0x0010
    mov es, ax
    mov ax, [es:0x00]
    cmp ax, 0x5A4D
    je .fn4b1_mz
    cmp ax, 0x4D5A
    je .fn4b1_mz
    ; Non-MZ (.COM / raw): SS:SP = child_psp:FFFE, CS:IP = child_psp:0100
    mov ax, bx
    pop bx                      ; caller BX
    pop es                      ; caller ES
    mov word [es:bx + 0x0E], 0xFFFE
    mov [es:bx + 0x10], ax      ; SS
    mov word [es:bx + 0x12], 0x0100
    mov [es:bx + 0x14], ax      ; CS
    jmp .fn4b1_done
.fn4b1_mz:
    ; Relocate MZ .EXE loaded at ES = child_psp + 0x10 and strip the MZ header
    ; so the load module sits at image_seg = child_psp + 0x10 (MS-DOS contract).
    mov cx, [es:0x06]           ; e_crlc
    mov ax, [es:0x08]           ; e_cparhdr
    mov bx, es                  ; BX = final image_seg (child_psp + 0x10)
    mov dx, bx
    add dx, ax                  ; DX = raw_image_seg (child_psp + 0x10 + e_cparhdr)
    push ax                     ; save e_cparhdr for header-strip shift
    mov ax, [es:0x04]           ; e_cp (512-byte pages in file)
    push ax                     ; save e_cp for header-strip shift
    mov ax, [es:0x0E]
    add ax, bx
    mov [exe_ss], ax
    mov ax, [es:0x10]
    mov [exe_sp], ax
    mov ax, [es:0x14]
    mov [exe_ip], ax
    mov ax, [es:0x16]
    add ax, bx
    mov [exe_cs], ax
    mov si, [es:0x18]           ; e_lfarlc
    push ds
    test cx, cx
    jz .fn4b1_rel_done
.fn4b1_rel:
    mov di, [es:si]
    mov ax, [es:si + 2]
    add si, 4
    add ax, dx                  ; patch inside raw_image_seg while header is present
    mov ds, ax
    add [di], bx                ; relocate relative to final image_seg
    loop .fn4b1_rel
.fn4b1_rel_done:
    pop ds
    pop ax                      ; AX = e_cp
    pop cx                      ; CX = e_cparhdr
    test cx, cx
    jz .fn4b1_shift_done
    test ax, ax
    jz .fn4b1_shift_done
    ; Total paragraphs to move = e_cp * 32 - e_cparhdr (safe for >64 KB EXEs)
    shl ax, 1
    shl ax, 1
    shl ax, 1
    shl ax, 1
    shl ax, 1                   ; AX = e_cp * 32 paragraphs
    sub ax, cx
    jbe .fn4b1_shift_done
    push ds
    mov dx, bx                  ; DX = dst seg (image_seg)
    add cx, bx                  ; CX = src seg (raw_image_seg)
    mov bx, ax                  ; BX = remaining paragraphs
    cld
.fn4b1_shift_para:
    mov ds, cx
    mov es, dx
    xor si, si
    xor di, di
    push cx
    mov cx, 8                   ; 8 words = 16 bytes (1 paragraph)
    rep movsw
    pop cx
    inc cx
    inc dx
    dec bx
    jnz .fn4b1_shift_para
    pop ds
.fn4b1_shift_done:
    ; Copy cmdline from caller param block if present (before popping ES:BX)
    pop bx                      ; caller BX
    pop es                      ; caller ES
    mov ax, [exe_sp]
    mov [es:bx + 0x0E], ax
    mov ax, [exe_ss]
    mov [es:bx + 0x10], ax
    mov ax, [exe_ip]
    mov [es:bx + 0x12], ax
    mov ax, [exe_cs]
    mov [es:bx + 0x14], ax
.fn4b1_done:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn4b1_nf:
    call restore_path_drive
.fn4b1_nf_nr:
    add sp, 4                   ; discard saved caller ES:BX
    mov word [cs:last_err_ax], 0x0002
    mov ax, 0x0002
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_4b_exec:
    cmp byte [cs:exec_depth], 0
    je .fn_4b_depth_ok
    mov ax, 0x0008
    call iret_set_cf
    iret
.fn_4b_depth_ok:
    ; Save parent frame regs on parent stack, then record SS:SP
    push ds
    push es
    push bp
    push si
    push di
    push bx
    push cx
    push dx

    ; Save cmdline pointer from caller ES:BX+2
    mov ax, [es:bx + 2]
    mov [cs:exec_cmd_off], ax
    mov ax, [es:bx + 4]
    mov [cs:exec_cmd_seg], ax

    ; Copy full path (drive + subdir + filename) from caller DS:DX into CS:sfn_raw_buf
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn_4b_cpy:
    lodsb
    stosb
    test al, al
    jz .fn_4b_cpy_end
    loop .fn_4b_cpy
    mov byte [es:di], 0
.fn_4b_cpy_end:
    push cs
    pop ds
    call apply_path_drive
    jc .fn_4b_notfound_nr
    call load_fat_and_root
    jc .fn_4b_notfound
    call resolve_sfn_parent_dir
    jc .fn_4b_notfound
    call find_dir_sfn_entry
    jc .fn_4b_notfound

    ; AX = first cluster; leave 1 paragraph at mcb_next_seg for child MCB header
    mov bx, [mcb_next_seg]
    inc bx
    jc .fn_4b_oom
    cmp bx, [mcb_limit_seg]
    jae .fn_4b_oom
    mov [exec_child_psp], bx
    add bx, 0x10
    jc .fn_4b_oom
    cmp bx, [mcb_limit_seg]
    jae .fn_4b_oom
    mov [exec_seg], bx
    mov word [mz_load_end], 0xFFFF
.fn_4b_load:
    cmp ax, 2
    jb .fn_4b_loaded
    call is_eoc_cluster
    jc .fn_4b_loaded
    mov bx, [exec_seg]
    cmp bx, [mz_load_end]
    jae .fn_4b_loaded
    push ax
    call get_cluster_paras
    add ax, [exec_seg]
    cmp ax, [mcb_limit_seg]
    pop ax
    ja .fn_4b_oom
    push ax
    call cl_to_lba_cx
    mov dx, [exec_seg]
    call fd_read_sectors
    pop ax
    jc .fn_4b_notfound
    mov bx, [exec_child_psp]
    add bx, 0x10
    cmp [exec_seg], bx
    jne .fn_4b_not_first
    push es
    push ax
    mov es, bx
    call calc_mz_load_end
    jc .fn_4b_no_lim
    mov [mz_load_end], ax
.fn_4b_no_lim:
    pop ax
    pop es
.fn_4b_not_first:
    call advance_exec_seg
    call next_fat12_cluster
    jmp .fn_4b_load

.fn_4b_loaded:
    call restore_path_drive
    ; Save parent stack pointer + parent MCB/PSP/redirection/alloc table
    mov [exec_parent_ss], ss
    mov [exec_parent_sp], sp
    mov ax, [cur_psp]
    mov [exec_parent_psp], ax
    mov ax, [mcb_next_seg]
    mov [exec_parent_mcb], ax
    mov ax, [redir_hdl_1]
    mov [exec_parent_redir1], ax
    mov ax, [redir_hdl_2]
    mov [exec_parent_redir2], ax
    mov ax, [dta_seg]
    mov [exec_parent_dta_seg], ax
    mov ax, [dta_off]
    mov [exec_parent_dta_off], ax
    push cs
    pop es
    mov si, mcb_alloc_tab
    mov di, exec_parent_mcb_tab
    mov cx, 16 * 5
    cld
    rep movsb
    mov di, mcb_alloc_tab
    mov cx, 16 * 5
    xor al, al
    rep stosb

    ; Write MCB header at child_psp - 1
    mov bx, [exec_child_psp]
    dec bx
    mov es, bx
    inc bx
    mov byte [es:0x00], 'Z'
    mov [es:0x01], bx
    mov ax, [mcb_limit_seg]
    sub ax, bx
    mov [es:0x03], ax

    ; Build 256-byte child PSP at child_psp:0000
    mov es, bx
    xor di, di
    mov cx, 128
    xor ax, ax
    rep stosw
    mov word [es:0x00], 0x20CD
    mov ax, [mcb_limit_seg]
    mov [es:0x02], ax
    mov ax, [exec_parent_psp]
    mov [es:0x16], ax

    ; Copy cmdline tail from exec_cmd_seg:exec_cmd_off -> child_psp:0080 (up to 128 B)
    mov ax, [exec_cmd_seg]
    test ax, ax
    jz .fn_4b_empty_cmd
    push ds
    mov ds, ax
    mov si, [cs:exec_cmd_off]
    mov di, 0x0080
    mov cx, 128
    cld
    rep movsb
    pop ds
    jmp .fn_4b_go
.fn_4b_empty_cmd:
    mov word [es:0x0080], 0x0D00

.fn_4b_go:
    mov [cur_psp], bx
    mov [dta_seg], bx
    mov word [dta_off], 0x0080
    mov byte [exec_depth], 1
    ; Check MZ/ZM header at child_psp+0x10:0000
    push es
    mov ax, bx
    add ax, 0x10
    mov es, ax
    mov ax, [es:0x00]
    cmp ax, 0x5A4D
    je .fn_4b_mz
    cmp ax, 0x4D5A
    je .fn_4b_mz
    pop es

    mov ax, bx
    add ax, 0x1001              ; leave 1 paragraph for child MCB below child_psp
    cmp ax, [mcb_limit_seg]
    jbe .fn_4b_mcb_ok
    mov ax, [mcb_limit_seg]
.fn_4b_mcb_ok:
    mov [mcb_next_seg], ax

    ; Launch child .COM at child_psp:0100
    cli
    mov ds, bx
    mov es, bx
    mov ss, bx
    mov sp, 0xFFFE
    xor ax, ax
    push ax
    push bx
    mov ax, 0x0100
    push ax
    sti
    retf

.fn_4b_mz:
    ; Validate MZ image size against loaded paragraphs (ES = child_psp+0x10)
    mov ax, [exec_seg]
    mov dx, es
    sub ax, dx                  ; AX = loaded_paras
    call validate_mz_image
    jnc .fn_4b_mz_ok
    pop es
    mov byte [exec_depth], 0
    mov ax, [exec_parent_psp]
    mov [cur_psp], ax
    mov ax, [exec_parent_mcb]
    mov [mcb_next_seg], ax
    mov ax, [exec_parent_redir1]
    mov [redir_hdl_1], ax
    mov ax, [exec_parent_redir2]
    mov [redir_hdl_2], ax
    mov ax, [exec_parent_dta_seg]
    mov [dta_seg], ax
    mov ax, [exec_parent_dta_off]
    mov [dta_off], ax
    push cs
    pop es
    mov si, exec_parent_mcb_tab
    mov di, mcb_alloc_tab
    mov cx, 16 * 5
    cld
    rep movsb
    mov word [cs:last_err_ax], 0x000B
    mov ax, 0x000B              ; invalid format / truncated EXE
    jmp .fn_4b_err
.fn_4b_mz_ok:
    ; Relocate MZ .EXE loaded at child_psp+0x10:0000 (ES = child_psp+0x10)
    ; and strip the MZ header so load_module:0000 sits at child_psp+0x10:0000 (child_psp:0100).
    mov cx, [es:0x06]           ; e_crlc
    mov ax, [es:0x08]           ; e_cparhdr
    push ax                     ; save e_cparhdr for header-strip shift
    push word [es:0x04]         ; save e_cp for header-strip shift
    push bx                     ; save child_psp
    mov bx, es                  ; BX = final image_seg (child_psp + 0x10)
    mov dx, bx
    add dx, ax                  ; DX = raw_image_seg (child_psp + 0x10 + e_cparhdr)
    mov ax, [es:0x0E]
    add ax, bx
    mov [exe_ss], ax
    mov ax, [es:0x10]
    mov [exe_sp], ax
    mov ax, [es:0x14]
    mov [exe_ip], ax
    mov ax, [es:0x16]
    add ax, bx
    mov [exe_cs], ax
    mov si, [es:0x18]           ; e_lfarlc
    push ds
    test cx, cx
    jz .fn_4b_mz_rel_done
.fn_4b_mz_rel:
    mov di, [es:si]
    mov ax, [es:si + 2]
    add si, 4
    add ax, dx                  ; patch inside raw_image_seg while header is present
    mov ds, ax
    add [di], bx                ; relocate relative to final image_seg
    loop .fn_4b_mz_rel
.fn_4b_mz_rel_done:
    pop ds
    call calc_mz_mcb_next       ; reads e_minalloc from ES:0x0A before header strip
    pop bx                      ; restore child_psp
    pop cx                      ; e_cp
    pop dx                      ; e_cparhdr
    push ax                     ; save mcb_next_seg
    mov ax, cx                  ; AX = e_cp
    mov cx, dx                  ; CX = e_cparhdr
    push bx
    mov bx, es                  ; BX = final image_seg (child_psp + 0x10)
    call strip_mz_header
    pop bx                      ; restore child_psp
    pop ax                      ; restore mcb_next_seg
    pop es
    mov [mcb_next_seg], ax
    cli
    mov ds, bx
    mov es, bx
    mov ss, [cs:exe_ss]
    mov sp, [cs:exe_sp]
    push word [cs:exe_cs]
    push word [cs:exe_ip]
    sti
    retf

.fn_4b_notfound:
    call restore_path_drive
.fn_4b_notfound_nr:
    mov word [cs:last_err_ax], 0x0002
    mov ax, 0x0002
    jmp .fn_4b_err
.fn_4b_oom:
    call restore_path_drive
    mov word [cs:last_err_ax], 0x0008
    mov ax, 0x0008
.fn_4b_err:
    pop dx
    pop cx
    pop bx
    pop di
    pop si
    pop bp
    pop es
    pop ds
    call iret_set_cf
    iret

.fn_1b:
    ; Get Default (1Bh) / Specified (1Ch, DL=0:def,1:A,2:B,>=3:invalid) Drive Allocation Info
    push cs
    pop ds
    mov al, [cur_drive]
    cmp ah, 0x1C
    jne .fn1b_have_drv
    test dl, dl
    jz .fn1b_have_drv
    cmp dl, [num_drives]
    ja .fn1b_bad
    mov al, dl
    dec al                      ; 0=A:, 1=B:, 2=C:
.fn1b_have_drv:
    call get_hdd_state_for_al
    jc .fn1b_fdd
    ; HDD dynamic BPB values from CS:SI
    mov al, [cs:si + 1]         ; disk_spc
    mov cx, 512
    mov dx, [cs:si + 18]        ; disk_max_cl
    sub dx, 2
    mov bx, media_id_hdd
    iret
.fn1b_fdd:
    ; 3-mode FDD (1.2MB 2HD / 1.44MB / 2DD)
    mov al, [cs:fdd_spc]
    mov cx, [cs:fdd_bps]
    mov dx, [cs:fdd_max_cl]
    sub dx, 2
    mov bx, fdd_media
    iret
.fn1b_bad:
    mov al, 0xFF
    iret

.fn_2b:
    ; Set Date: CX=year, DH=month, DL=day -> AL=00h valid / FFh invalid
    cmp cx, 1980
    jb .fn2b_bad
    cmp cx, 2099
    ja .fn2b_bad
    cmp dh, 1
    jb .fn2b_bad
    cmp dh, 12
    ja .fn2b_bad
    cmp dl, 1
    jb .fn2b_bad
    cmp dl, 31
    ja .fn2b_bad
    mov [cs:sw_year], cx
    mov [cs:sw_month], dh
    mov [cs:sw_day], dl
    mov byte [cs:sw_date_set], 1
    xor al, al
    iret
.fn2b_bad:
    mov al, 0xFF
    iret

.fn_2d:
    ; Set Time: CH=hour, CL=min, DH=sec, DL=hundredths
    cmp ch, 24
    jae .fn2d_bad
    cmp cl, 60
    jae .fn2d_bad
    cmp dh, 60
    jae .fn2d_bad
    cmp dl, 100
    jae .fn2d_bad
    mov [cs:sw_hour], ch
    mov [cs:sw_min], cl
    mov [cs:sw_sec], dh
    mov [cs:sw_hsec], dl
    mov byte [cs:sw_time_set], 1
    xor al, al
    iret
.fn2d_bad:
    mov al, 0xFF
    iret

.fn_39:
    ; MKDIR: DS:DX = ASCIIZ name (supports hierarchical subdirectories)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn39_cp:
    lodsb
    stosb
    test al, al
    jz .fn39_cp_done
    loop .fn39_cp
    mov byte [es:di], 0
.fn39_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn39_fail_pnf_nr
    call load_fat_and_root
    jc .fn39_fail_pnf
    call resolve_sfn_parent_dir
    jc .fn39_fail_pnf
    ; Reject if a subdirectory or file with the same name already exists in parent
    mov ax, [cur_op_dir_cl]
    call dir_find_subdir_cl
    jnc .fn39_fail
    mov ax, [cur_op_dir_cl]
    call find_dir_sfn_entry
    jnc .fn39_fail
    mov ax, [cur_op_dir_cl]
    call find_free_dir_slot
    jc .fn39_fail
    push dx                     ; save dir slot
    call alloc_free_cluster
    pop dx
    jc .fn39_fail
    ; AX = new cluster, DX = dir slot
    push ax
    push dx
    ; Zero new cluster in TMP_SEG and create "." and ".." entries
    mov word [cs:tmp_cache_cl], 0
    push ax
    call get_cluster_bytes
    mov cx, ax
    shr cx, 1                   ; word count = cluster_bytes / 2
    mov ax, TMP_SEG
    mov es, ax
    xor di, di
    xor ax, ax
    rep stosw
    pop ax
    mov word [es:0], 0x202E     ; ". "
    mov cx, 9
    mov di, 2
    push ax
    mov al, ' '
    rep stosb
    pop ax
    mov byte [es:11], 0x10
    mov [es:26], ax             ; "." first cluster = self

    push ax
    mov word [es:32], 0x2E2E    ; ".."
    mov cx, 9
    mov di, 34
    mov al, ' '
    rep stosb
    mov byte [es:32 + 11], 0x10
    mov ax, [cur_op_dir_cl]
    mov [es:32 + 26], ax        ; ".." parent cluster (0=root)
    pop ax

    call cl_to_lba_cx
    mov dx, TMP_SEG
    call fd_write_sectors
    pop dx
    pop ax
    jc .fn39_fail

    ; Write directory entry (attr = 0x10) into parent slot DX
    push es
    push ax
    push dx
    mov ax, [cur_op_dir_cl]
    mov bx, dx
    call dir_read_entry         ; ES:SI -> slot (ROOT_SEG or TMP_SEG)
    pop dx
    jc .fn39_ent_err
    mov di, si
    push di
    xor ax, ax
    mov cx, 16
    rep stosw
    pop di
    mov si, sfn_buf
    mov cx, 11
    rep movsb
    mov byte [es:di], 0x10      ; directory attribute
    pop ax
    mov [es:di - 11 + 26], ax   ; first cluster
    pop es
    cmp word [cur_op_dir_cl], 0
    je .fn39_mark_root
    call dir_flush_last_sub
    jmp .fn39_sync
.fn39_mark_root:
    mov ax, dx
    call mark_or_flush_root_idx
.fn39_sync:
    call sync_fat_and_root
    call restore_path_drive
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn39_ent_err:
    pop ax
    pop es
    jmp .fn39_fail
.fn39_fail_pnf:
    call restore_path_drive
.fn39_fail_pnf_nr:
    mov word [last_err_ax], 0x0003
    mov ax, 0x0003
    jmp .fn39_err_out
.fn39_fail:
    call restore_path_drive
    mov word [last_err_ax], 0x0005
    mov ax, 0x0005
.fn39_err_out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_3a:
    ; RMDIR: DS:DX = ASCIIZ name
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn3a_cp:
    lodsb
    stosb
    test al, al
    jz .fn3a_cp_done
    loop .fn3a_cp
    mov byte [es:di], 0
.fn3a_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn3a_nf
    call strip_path_prefix
    mov di, ext_empty
    call parse_sfn_name
    call load_fat_and_root
    jc .fn3a_nf
    ; Locate directory entry (must have attr & 0x10) across all root entries
    xor bx, bx
.fn3a_find:
    xor ax, ax
    call dir_read_entry
    jc .fn3a_nf
    mov al, [es:si]
    test al, al
    jz .fn3a_nf
    cmp al, 0xE5
    je .fn3a_nxt
    cmp byte [es:si + 11], 0x0F
    je .fn3a_nxt
    push bx
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop bx
    je .fn3a_found
.fn3a_nxt:
    inc bx
    jmp .fn3a_find
.fn3a_found:
    xor ax, ax
    call dir_read_entry         ; reload ES:SI -> matched entry
    jc .fn3a_nf
    test byte [es:si + 11], 0x10
    jz .fn3a_nf
    mov ax, [es:si + 26]        ; dir cluster
    mov byte [es:si], 0xE5      ; mark deleted
    push ax
    mov ax, bx
    call mark_or_flush_root_idx
    pop ax
    call free_fat12_chain
    call sync_fat_and_root
    call restore_path_drive
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn3a_nf:
    call restore_path_drive
    mov word [last_err_ax], 0x0003
    mov ax, 0x0003
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_3b:
    ; CHDIR: full hierarchical subdirectory navigation per drive (SPEC-0036)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn3b_cp:
    lodsb
    stosb
    test al, al
    jz .fn3b_cp_done
    loop .fn3b_cp
    mov byte [es:di], 0
.fn3b_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn3b_nf_nr
    call load_fat_and_root
    jc .fn3b_nf
    ; Skip optional "X:" prefix
    mov si, sfn_raw_buf
    cmp byte [si], 0
    je .fn3b_ok
    cmp byte [si + 1], ':'
    jne .fn3b_res
    add si, 2
.fn3b_res:
    call resolve_dir_path
    jc .fn3b_nf
    ; Store cwd_clusters[cur_drive] = tmp_dir_cl
    push ax
    xor bh, bh
    mov bl, [cur_drive]
    shl bx, 1
    mov ax, [tmp_dir_cl]
    mov [cwd_clusters + bx], ax
    ; Store cwd_paths[cur_drive] = tmp_dir_path
    push cs
    pop es
    xor bh, bh
    mov bl, [cur_drive]
    mov cl, 6
    shl bx, cl
    mov di, cwd_paths
    add di, bx
    mov si, tmp_dir_path
.fn3b_save_p:
    lodsb
    stosb
    test al, al
    jnz .fn3b_save_p
    pop ax
.fn3b_ok:
    call restore_path_drive
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn3b_nf:
    call restore_path_drive
.fn3b_nf_nr:
    mov word [last_err_ax], 0x0003
    mov ax, 0x0003
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_45:
    ; DUP: BX = handle (0..FTAB_MAX_HDL) -> AX = new duplicated handle
    cmp bx, FTAB_MAX_HDL
    ja .fn45_bad
    cmp bx, 5
    jae .fn45_ftab
    mov ax, bx
    call iret_clr_cf
    iret
.fn45_ftab:
    push bx
    push cx
    push si
    push di
    push ds
    push es
    push cs
    pop ds
    push cs
    pop es
    sub bx, 5
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax                  ; SI = source ftab slot
    cmp byte [si], 0
    je .fn45_ftab_bad
    ; Find free slot
    mov bx, ftab
    mov cx, FTAB_SLOTS
    xor dx, dx
.fn45_scan:
    cmp byte [bx], 0
    je .fn45_copy
    add bx, 12
    inc dx
    loop .fn45_scan
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    mov word [cs:last_err_ax], 0x0004
    mov ax, 0x0004              ; too many open files
    call iret_set_cf
    iret
.fn45_copy:
    push bx
    push dx
    push si
    ; Copy parallel arrays (ftab_dir_cl, ftab_size_hi, ftab_pos_hi)
    call ftab_slot_word_idx      ; BX = src_idx * 2
    mov si, bx
    mov di, dx
    shl di, 1                   ; DI = dst_idx * 2
    mov ax, [ftab_dir_cl + si]
    mov [ftab_dir_cl + di], ax
    mov ax, [ftab_size_hi + si]
    mov [ftab_size_hi + di], ax
    mov ax, [ftab_pos_hi + si]
    mov [ftab_pos_hi + di], ax
    pop si
    pop dx
    pop bx
    mov di, bx
    mov cx, 12
    rep movsb
    mov ax, dx
    add ax, 5                   ; AX = new handle
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn45_ftab_bad:
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
.fn45_bad:
    mov word [cs:last_err_ax], 0x0006
    mov ax, 0x0006
    call iret_set_cf
    iret

.fn_46:
    ; DUP2: BX = source handle, CX = target handle (0..FTAB_MAX_HDL)
    cmp bx, FTAB_MAX_HDL
    ja .fn45_bad
    cmp cx, FTAB_MAX_HDL
    ja .fn45_bad
    cmp cx, 1
    je .fn46_r1
    cmp cx, 2
    je .fn46_r2
    cmp bx, cx
    je .fn46_ok
    cmp bx, 5
    jb .fn46_ok
    cmp cx, 5
    jb .fn46_ok
    jmp .fn46_ftab_copy
.fn46_r1:
    cmp bx, 5
    jae .fn46_r1_set
    mov word [cs:redir_hdl_1], 0xFFFF
    call iret_clr_cf
    iret
.fn46_r1_set:
    call is_hdl_bx_nul
    jc .fn46_r1_nul
    mov [cs:redir_hdl_1], bx
    call iret_clr_cf
    iret
.fn46_r1_nul:
    mov word [cs:redir_hdl_1], 0xFFFE
    call iret_clr_cf
    iret
.fn46_r2:
    cmp bx, 5
    jae .fn46_r2_set
    mov word [cs:redir_hdl_2], 0xFFFF
    call iret_clr_cf
    iret
.fn46_r2_set:
    call is_hdl_bx_nul
    jc .fn46_r2_nul
    mov [cs:redir_hdl_2], bx
    call iret_clr_cf
    iret
.fn46_r2_nul:
    mov word [cs:redir_hdl_2], 0xFFFE
    call iret_clr_cf
    iret
.fn46_ftab_copy:
    push bx
    push cx
    push si
    push di
    push ds
    push es
    push cs
    pop ds
    push cs
    pop es
    sub bx, 5
    push bx                     ; save src_idx
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax                  ; SI = source slot
    cmp byte [si], 0
    jne .fn46_src_ok
    add sp, 2
    jmp .fn45_ftab_bad
.fn46_src_ok:
    mov al, 12
    mov bl, cl
    sub bl, 5
    push bx                     ; save dst_idx
    mul bl
    mov di, ftab
    add di, ax                  ; DI = target slot
    mov cx, 12
    rep movsb
    pop di                      ; dst_idx
    pop si                      ; src_idx
    shl si, 1
    shl di, 1
    mov ax, [ftab_dir_cl + si]
    mov [ftab_dir_cl + di], ax
    mov ax, [ftab_size_hi + si]
    mov [ftab_size_hi + di], ax
    mov ax, [ftab_pos_hi + si]
    mov [ftab_pos_hi + di], ax
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
.fn46_ok:
    call iret_clr_cf
    iret

.fn_5b:
    ; Create New File (fail with 0x0050 if already exists)
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn5b_cp:
    lodsb
    stosb
    test al, al
    jz .fn5b_cp_done
    loop .fn5b_cp
    mov byte [es:di], 0
.fn5b_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call apply_path_drive
    jc .fn5b_baddrv
    call load_fat_and_root
    jc .fn5b_ioerr
    call resolve_sfn_parent_dir
    jc .fn5b_pathnf
    cmp byte [sfn_buf], ' '
    je .fn5b_ioerr
    call find_dir_sfn_entry
    jnc .fn5b_exists
    call restore_path_drive
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    jmp .fn_3c
.fn5b_exists:
    call restore_path_drive
    mov word [last_err_ax], 0x0050
    mov ax, 0x0050
    jmp .fn5b_err_out
.fn5b_pathnf:
    call restore_path_drive
    mov word [last_err_ax], 0x0003
    mov ax, 0x0003
    jmp .fn5b_err_out
.fn5b_ioerr:
    call restore_path_drive
    mov word [last_err_ax], 0x0005
    mov ax, 0x0005
    jmp .fn5b_err_out
.fn5b_baddrv:
    mov word [last_err_ax], 0x000F
    mov ax, 0x000F
.fn5b_err_out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_3c:
    ; CREAT: DS:DX=ASCIIZ name, CX=attr -> AX=handle(5..8), CF=0
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    mov [cs:wr_attr], cl
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn3c_cp:
    lodsb
    stosb
    test al, al
    jz .fn3c_cp_done
    loop .fn3c_cp
    mov byte [es:di], 0
.fn3c_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call is_sfn_raw_nul
    jnc .fn3d_open_nul
    call apply_path_drive
    jc .fn3c_baddrv
    call load_fat_and_root
    jc .fn3c_fail_r
    call resolve_sfn_parent_dir
    jc .fn3c_pathnf
    cmp byte [sfn_buf], ' '
    je .fn3c_fail_r

    ; Check if file already exists in target dir; if so, free chain & reuse slot
    call find_dir_sfn_entry
    jc .fn3c_new
    ; DX=dir_idx, AX=first_cluster, ES:SI -> entry
    push dx
    call free_fat12_chain
    pop dx
    jmp .fn3c_init_ent

.fn3c_new:
    mov ax, [cur_op_dir_cl]
    call find_free_dir_slot
    jc .fn3c_fail_r
    ; DX = dir_idx, ES:SI -> free entry

.fn3c_init_ent:
    push dx
    mov di, si                  ; ES:DI -> 32-byte entry (ROOT_SEG or TMP_SEG)
    ; Zero 32-byte entry and write SFN + attr
    xor ax, ax
    mov cx, 16
    push di
    rep stosw
    pop di
    mov si, sfn_buf
    mov cx, 11
    rep movsb
    mov al, [wr_attr]
    mov [es:di], al             ; +11 attr
    pop dx                      ; DX = dir_idx

    ; Flush subdir entry immediately if in a subdirectory
    cmp word [cur_op_dir_cl], 0
    je .fn3c_mark_root
    call dir_flush_last_sub
    jmp .fn3c_alloc_slot
.fn3c_mark_root:
    mov ax, dx
    call mark_or_flush_root_idx

.fn3c_alloc_slot:
    ; Allocate handle slot (ftab: 12 bytes/slot)
    mov bx, ftab
    mov cx, FTAB_SLOTS
    xor si, si
.fn3c_slot:
    cmp byte [bx], 0
    je .fn3c_got_slot
    add bx, 12
    inc si
    loop .fn3c_slot
    call restore_path_drive
    mov word [last_err_ax], 0x0004
    mov ax, 0x0004
    jmp .fn3c_err_out

.fn3c_got_slot:
    mov byte [bx], 1            ; used
    mov al, [cs:cur_drive]
    mov [bx + 1], al            ; drive (0=A:, 1=B:)
    mov word [bx + 2], 0        ; first_cluster = 0
    mov word [bx + 4], 0        ; curr_cluster = 0
    mov word [bx + 6], 0        ; size_lo = 0
    mov word [bx + 8], 0        ; pos_lo = 0
    mov [bx + 10], dx           ; dir_idx
    push bx
    mov bx, si
    shl bx, 1
    mov ax, [cur_op_dir_cl]
    mov [ftab_dir_cl + bx], ax
    mov word [ftab_size_hi + bx], 0
    mov word [ftab_pos_hi + bx], 0
    call lseek_cache_inv
    pop bx
    cmp byte [cs:path_drv_switched], 1
    jne .fn3c_no_flush
    call flush_dirty_meta
.fn3c_no_flush:
    call restore_path_drive
    mov ax, si
    add ax, 5
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret

.fn3c_pathnf:
    call restore_path_drive
    mov word [last_err_ax], 0x0003
    mov ax, 0x0003
    jmp .fn3c_err_out
.fn3c_baddrv:
    mov word [last_err_ax], 0x000F
    mov ax, 0x000F
    jmp .fn3c_err_out
.fn3c_fail_r:
    call restore_path_drive
.fn3c_fail:
    mov word [last_err_ax], 0x0005
    mov ax, 0x0005
.fn3c_err_out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_3d:
    ; OPEN: AL=access mode (0=R,1=W,2=RW), DS:DX=ASCIIZ name -> AX=handle, CF=0
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Validate access mode (AL & 0x07 must be 0, 1, or 2)
    mov ah, al
    and ah, 0x07
    cmp ah, 2
    ja .fn3d_badmode

    ; Copy ASCIIZ name from caller DS:DX into kernel sfn_raw_buf (max 63 bytes)
    mov si, dx
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.fn3d_cp:
    lodsb
    stosb
    test al, al
    jz .fn3d_cp_done
    loop .fn3d_cp
    mov byte [es:di], 0
.fn3d_cp_done:
    push cs
    pop ds
    mov si, sfn_raw_buf
    call is_sfn_raw_nul
    jnc .fn3d_open_nul
    call apply_path_drive
    jc .fn3d_notfound_nr
    call load_fat_and_root
    jc .fn3d_notfound
    call resolve_sfn_parent_dir
    jc .fn3d_notfound
    call find_dir_sfn_entry
    jc .fn3d_notfound
    ; AX = first_cluster, [last_found_size_lo] = size_lo
    mov dx, [cs:last_found_size_lo]
    mov cl, [cs:cur_drive]      ; save opened drive before restoring cur_drive
    call restore_path_drive
    ; AX = first_cluster, DX = size_lo

    ; Allocate a free file slot (0..FTAB_SLOTS-1 -> handle 5..FTAB_MAX_HDL, 12 bytes/slot)
    mov bx, ftab
    push cx
    mov cx, FTAB_SLOTS
    xor si, si
.fn3d_slot:
    cmp byte [bx], 0
    je .fn3d_got_slot
    add bx, 12
    inc si
    loop .fn3d_slot
    pop cx
    mov ax, 0x0004              ; too many open files
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret
.fn3d_got_slot:
    pop cx
    mov byte [bx], 1            ; used
    mov [bx + 1], cl            ; drive (0=A:, 1=B:)
    mov [bx + 2], ax            ; first_cluster
    push ax
    push bx
    mov bx, si
    shl bx, 1
    mov ax, [cs:cur_op_dir_cl]
    mov [cs:ftab_dir_cl + bx], ax
    mov ax, [cs:last_found_size_hi]
    mov [cs:ftab_size_hi + bx], ax
    mov word [cs:ftab_pos_hi + bx], 0
    call lseek_cache_inv
    pop bx
    pop ax
    jmp .fn3d_finish_slot
.fn3d_open_nul:
    mov bx, ftab
    mov cx, FTAB_SLOTS
    xor si, si
.fn3d_nul_slot:
    cmp byte [bx], 0
    je .fn3d_nul_got
    add bx, 12
    inc si
    loop .fn3d_nul_slot
    mov ax, 0x0004
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret
.fn3d_nul_got:
    mov byte [bx], 2            ; NUL device slot
    mov byte [bx + 1], 0
    mov word [bx + 2], 0
    mov word [bx + 4], 0
    mov word [bx + 6], 0
    mov word [bx + 8], 0
    mov word [bx + 10], 0
    mov ax, si
    add ax, 5
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn3d_badmode:
    mov word [cs:last_err_ax], 0x000C
    mov ax, 0x000C              ; invalid access code
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret
.fn3d_finish_slot:
    mov [bx + 4], ax            ; curr_cluster
    mov [bx + 6], dx            ; size_lo
    mov word [bx + 8], 0        ; pos_lo
    mov ax, [cs:last_found_dir_idx]
    mov [bx + 10], ax           ; dir_idx (allows AH=40h to update size/first_cluster on OPEN R/W)
    mov ax, si
    add ax, 5                   ; handle 5..8
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn3d_notfound:
    call restore_path_drive
.fn3d_notfound_nr:
    mov word [last_err_ax], 0x0002
    mov ax, 0x0002              ; file not found
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret

.fn_3e:
    ; CLOSE: BX = handle (5..8)
    push bx
    push ds
    push cs
    pop ds
    cmp bx, 5
    jb .fn3e_bad
    cmp bx, FTAB_MAX_HDL
    ja .fn3e_bad
    cmp bx, [cs:redir_hdl_1]
    jne .fn3e_chk_r2
    mov word [cs:redir_hdl_1], 0xFFFF
.fn3e_chk_r2:
    cmp bx, [cs:redir_hdl_2]
    jne .fn3e_do
    mov word [cs:redir_hdl_2], 0xFFFF
.fn3e_do:
    call lseek_cache_inv
    sub bx, 5
    mov al, 12
    mul bl
    mov bx, ftab
    add bx, ax
    cmp byte [bx], 0
    je .fn3e_bad
    cmp byte [bx], 2            ; NUL device: just free slot
    je .fn3e_nul
    mov byte [bx], 0
    mov al, [bx + 1]            ; handle drive (0=A:, 1=B:)
    call switch_to_hdl_drv
    call flush_dirty_meta
    call restore_hdl_drv
    pop ds
    pop bx
    call iret_clr_cf
    iret
.fn3e_nul:
    mov byte [bx], 0
    pop ds
    pop bx
    call iret_clr_cf
    iret
.fn3e_bad:
    mov word [last_err_ax], 0x0006
    mov ax, 0x0006              ; invalid handle
    pop ds
    pop bx
    call iret_set_cf
    iret

.fn_3f:
    ; READ: BX=handle, CX=count, DS:DX=caller buf -> AX=bytes read
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Save caller buffer ES:DI = caller DS:DX
    push ds
    pop es
    mov di, dx
    push cs
    pop ds

    cmp bx, 5
    jb .fn3f_bad
    cmp bx, FTAB_MAX_HDL
    ja .fn3f_bad
    sub bx, 5
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax
    cmp byte [si], 0
    je .fn3f_bad
    cmp byte [si], 2            ; NUL device: immediate EOF (AX=0)
    je .fn3f_nul

    mov al, [si + 1]            ; handle drive (0=A:, 1=B:)
    call switch_to_hdl_drv

    ; Clamp CX to remaining 32-bit bytes (size - pos)
    call ftab_slot_word_idx
    mov ax, [si + 6]
    sub ax, [si + 8]
    mov dx, [cs:ftab_size_hi + bx]
    sbb dx, [cs:ftab_pos_hi + bx]
    jc .fn3f_eof
    test dx, dx
    jnz .fn3f_cnt_ok            ; >= 64KB remaining
    cmp ax, cx
    jae .fn3f_cnt_ok
    mov cx, ax
    jmp .fn3f_cnt_ok
.fn3f_eof:
    xor cx, cx
.fn3f_cnt_ok:
    mov word [read_total], 0
    test cx, cx
    jz .fn3f_done

    ; Loop reading chunks from curr_cluster (single-cluster TMP_SEG cache!)
.fn3f_loop:
    test cx, cx
    jz .fn3f_done
    mov ax, [si + 4]            ; curr_cluster
    cmp ax, 2
    jb .fn3f_done
    call is_eoc_cluster
    jc .fn3f_done

    cmp ax, [tmp_cache_cl]
    je .fn3f_cached
    push ax
    push cx
    call cl_to_lba_cx
    mov dx, TMP_SEG
    call fd_read_sectors
    pop cx
    pop ax
    jc .fn3f_done
    mov [tmp_cache_cl], ax
.fn3f_cached:

    ; offset within cluster = pos_lo & (cluster_bytes - 1)
    push ax
    call get_cluster_bytes
    mov dx, ax
    pop ax
    mov bx, dx
    dec bx
    and bx, [si + 8]
    sub dx, bx                  ; bytes left in cluster
    cmp dx, cx
    jbe .fn3f_chunk_ok
    mov dx, cx
.fn3f_chunk_ok:
    ; Copy DX bytes from TMP_SEG:BX to ES:DI
    push ax
    push cx
    push si
    push ds
    mov ax, TMP_SEG
    mov ds, ax
    mov si, bx
    mov cx, dx
    rep movsb
    pop ds
    pop si
    pop cx
    pop ax

    push bx
    call ftab_slot_word_idx
    add [si + 8], dx            ; pos_lo += dx
    adc word [cs:ftab_pos_hi + bx], 0
    pop bx
    add [read_total], dx
    sub cx, dx

    ; If pos_lo hit cluster boundary, advance curr_cluster
    push ax
    call get_cluster_bytes
    dec ax
    test [si + 8], ax
    pop ax
    jnz .fn3f_loop
    push ax
    push cx
    call load_fat_and_root
    pop cx
    pop ax
    jc .fn3f_done
    call next_fat12_cluster
    mov [si + 4], ax
    jmp .fn3f_loop

.fn3f_done:
    call restore_hdl_drv
    mov ax, [read_total]
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
    iret
.fn3f_bad:
    mov ax, 0x0006
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_set_cf
    iret
.fn3f_nul:
    xor ax, ax
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    call iret_clr_cf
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

int21_tsr_common:
    ; INT 21h AH=31h: Terminate and Stay Resident (AL=rc, DX=paragraphs)
    mov [cs:last_rc], al
    mov byte [cs:sjis_lead], 0
    push cs
    pop ds
    cmp dx, 0x0010
    jae .tsr_min_ok
    mov dx, 0x0010
.tsr_min_ok:
    mov ax, [cur_base_psp]
    mov bx, ax
    add bx, dx
    cmp bx, [mcb_limit_seg]
    jbe .tsr_cap_ok
    mov bx, [mcb_limit_seg]
    mov dx, bx
    sub dx, ax
.tsr_cap_ok:
    ; Shrink resident MCB header at cur_base_psp - 1 to 'M', size = DX
    dec ax
    mov es, ax
    mov byte [es:0x00], 'M'
    mov [es:0x03], dx
    ; Advance base PSP past resident TSR
    mov [cur_base_psp], bx
    mov [cur_psp], bx
    mov [mcb_next_seg], bx
    push cs
    pop es
    cli
    mov ss, [kern_ss]
    mov sp, 0x0FFE
    sti
    jmp shell_loop

; find_root_slot_by_sfn: matches CS:sfn_buf in root (0..disk_root_entries-1) -> CF=0, AX=slot index
find_root_slot_by_sfn:
    push bx
    push cx
    push si
    push di
    push es
    xor bx, bx                  ; slot index
.l:
    xor ax, ax
    call dir_read_entry         ; ES:SI -> entry
    jc .nf
    mov al, [es:si]
    test al, al
    jz .nf
    cmp al, 0xE5
    je .next
    cmp byte [es:si + 11], 0x0F
    je .next
    push bx
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop bx
    je .found
.next:
    inc bx
    jmp .l
.found:
    mov ax, bx
    clc
    pop es
    pop di
    pop si
    pop cx
    pop bx
    ret
.nf:
    stc
    pop es
    pop di
    pop si
    pop cx
    pop bx
    ret

int21_exit_common:
    mov [cs:last_rc], al
    mov byte [cs:sjis_lead], 0
    ; If launched via INT 21h AX=4B00h, return directly to parent process
    cmp byte [cs:exec_depth], 0
    je .chk_4b01_term
    jmp .from_4b00
.chk_4b01_term:
    ; If a child loaded via AX=4B01h (cur_psp != cur_base_psp) terminates,
    ; jump to its PSP INT 22h terminate vector [cur_psp:0Ah..0Dh] when customized.
    mov bx, [cs:cur_psp]
    cmp bx, [cs:cur_base_psp]
    je .to_shell
    mov es, bx
    mov ax, [es:0x000C]         ; terminate seg
    test ax, ax
    jz .to_shell
    mov cx, cs
    cmp ax, cx                  ; default kernel int20_handler?
    je .to_shell
    mov dx, [es:0x000A]         ; terminate off
    mov cx, [es:0x0016]         ; parent PSP
    test cx, cx
    jz .to_shell
    cmp cx, bx
    je .to_shell
    cli
    mov [cs:cur_psp], cx
    mov [cs:mcb_next_seg], bx
    mov [cs:exec_term_off], dx
    mov [cs:exec_term_seg], ax
    mov ds, cx
    mov es, cx
    sti
    jmp far [cs:exec_term_off]
.from_4b00:
    cli
    mov byte [cs:exec_depth], 0
    mov ax, [cs:exec_parent_psp]
    mov [cs:cur_psp], ax
    mov ax, [cs:exec_parent_mcb]
    mov [cs:mcb_next_seg], ax
    mov ax, [cs:exec_parent_redir1]
    mov [cs:redir_hdl_1], ax
    mov ax, [cs:exec_parent_redir2]
    mov [cs:redir_hdl_2], ax
    mov ax, [cs:exec_parent_dta_seg]
    mov [cs:dta_seg], ax
    mov ax, [cs:exec_parent_dta_off]
    mov [cs:dta_off], ax
    push cs
    pop ds
    push cs
    pop es
    mov si, exec_parent_mcb_tab
    mov di, mcb_alloc_tab
    mov cx, 16 * 5
    cld
    rep movsb
    mov ss, [cs:exec_parent_ss]
    mov sp, [cs:exec_parent_sp]
    pop dx
    pop cx
    pop bx
    pop di
    pop si
    pop bp
    pop es
    pop ds
    call iret_clr_cf
    iret
.to_shell:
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

; stdout_put_al: outputs AL to redirected handle 1 (redir_hdl_1) if set, else console.
stdout_put_al:
    cmp word [cs:redir_hdl_1], 0xFFFF
    jne .redir
    call kbd_echo_al
    ret
.redir:
    cmp word [cs:redir_hdl_1], 0xFFFE
    je .drop
    push ax
    push bx
    push cx
    push dx
    push ds
    mov [cs:stdout_ch_buf], al
    push cs
    pop ds
    mov dx, stdout_ch_buf
    mov cx, 1
    mov bx, [cs:redir_hdl_1]
    mov ah, 0x40
    int 0x21
    pop ds
    pop dx
    pop cx
    pop bx
    pop ax
.drop:
    ret

; is_sfn_raw_nul: CS:sfn_raw_buf -> CF=0 if path refers to NUL device, CF=1 otherwise
is_sfn_raw_nul:
    push ax
    push si
    mov si, sfn_raw_buf
    cmp byte [cs:si], 0
    je .no
    cmp byte [cs:si + 1], ':'
    jne .skip_slash
    add si, 2
.skip_slash:
    cmp byte [cs:si], '\'
    je .adv
    cmp byte [cs:si], '/'
    jne .chk
.adv:
    inc si
.chk:
    mov al, [cs:si]
    and al, 0xDF
    cmp al, 'N'
    jne .no
    mov al, [cs:si + 1]
    and al, 0xDF
    cmp al, 'U'
    jne .no
    mov al, [cs:si + 2]
    and al, 0xDF
    cmp al, 'L'
    jne .no
    mov al, [cs:si + 3]
    test al, al
    jz .yes
    cmp al, '.'
    je .yes
    cmp al, ' '
    je .yes
.no:
    stc
    pop si
    pop ax
    ret
.yes:
    clc
    pop si
    pop ax
    ret

; is_hdl_bx_nul: BX=handle (5..FTAB_MAX_HDL) -> CF=1 if slot type==2 (NUL), else CF=0
is_hdl_bx_nul:
    push ax
    push bx
    push si
    cmp bx, 5
    jb .no
    cmp bx, FTAB_MAX_HDL
    ja .no
    sub bx, 5
    mov al, 12
    mul bl
    mov si, ftab
    add si, ax
    cmp byte [cs:si], 2
    jne .no
    stc
    pop si
    pop bx
    pop ax
    ret
.no:
    clc
    pop si
    pop bx
    pop ax
    ret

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
    mov al, [cs:kbd_seq_pos]
    cmp al, [cs:kbd_seq_len]
    jb .from_seq
    sti
    xor ah, ah
    int 0x18
    test al, al
    jnz .done
    ; Extended key (AL=0, AH=PC-98 scan code): translate via INT DCh fnkey_tbl (SPEC-0029)
    call kbd_expand_scancode
.done:
    ret
.from_seq:
    push bx
    xor bh, bh
    mov bl, al
    inc al
    mov [cs:kbd_seq_pos], al
    mov al, [cs:kbd_seq_buf + bx]
    xor ah, ah
    pop bx
    ret

; Input: AH = PC-98 INT 18h scan code (AL == 0)
; Output: AL = first translated byte (0 if unmapped), AH preserved for shell_loop
;         remaining bytes queued in kbd_seq_buf[1..len-1]
kbd_expand_scancode:
    push ax
    push bx
    push cx
    push si
    mov bl, ah
    ; F1..F10: 62h..6Bh -> offset (bl-62h)*16, len 16
    cmp bl, 0x62
    jb .chk_shift_f
    cmp bl, 0x6B
    ja .chk_shift_f
    sub bl, 0x62
    xor bh, bh
    mov cl, 4
    shl bx, cl
    mov si, fnkey_tbl
    add si, bx
    mov cx, 16
    jmp .check_label
.chk_shift_f:
    ; Shift+F1..F10: 82h..8Bh -> offset 240 + (bl-82h)*16, len 16
    cmp bl, 0x82
    jb .chk_edit
    cmp bl, 0x8B
    ja .chk_edit
    sub bl, 0x82
    xor bh, bh
    mov cl, 4
    shl bx, cl
    mov si, fnkey_tbl + 240
    add si, bx
    mov cx, 16
    jmp .check_label
.chk_edit:
    ; Editing / arrow keys: 36h..3Fh -> offset 480 + (bl-36h)*6, len 6
    cmp bl, 0x36
    jb .chk_e10
    cmp bl, 0x3F
    ja .chk_e10
    sub bl, 0x36
    mov al, 6
    mul bl
    mov si, fnkey_tbl + 480
    add si, ax
    mov cx, 6
    jmp .copy_seq
.chk_e10:
    cmp bl, 0xAE
    jne .unmapped
    mov si, fnkey_tbl + 480 + 60
    mov cx, 6
    jmp .copy_seq
.check_label:
    ; If first byte is FEh, skip 6-byte display label (FEh + 5 chars)
    cmp byte [cs:si], 0xFE
    jne .copy_seq
    add si, 6
    sub cx, 6
.copy_seq:
    xor bx, bx
.cp_loop:
    test cx, cx
    jz .cp_done
    mov al, [cs:si]
    test al, al
    jz .cp_done
    mov [cs:kbd_seq_buf + bx], al
    inc si
    inc bx
    dec cx
    jmp .cp_loop
.cp_done:
    test bx, bx
    jz .unmapped
    mov [cs:kbd_seq_len], bl
    mov byte [cs:kbd_seq_pos], 1
    mov al, [cs:kbd_seq_buf]
    jmp .exp_ret
.unmapped:
    xor al, al
.exp_ret:
    pop si
    pop cx
    pop bx
    ; Restore AH (scancode) while keeping AL (translated first byte)
    pop cx                      ; saved AX (CH = scancode)
    mov ah, ch
    ret

kbd_poll:
    push ax
    push ds
    xor ax, ax
    mov ds, ax
    cmp byte [0x0711], 0
    je .kp_no_fk
    mov al, [0x053A]
    and al, 0x01
    cmp al, [cs:last_fk_shift]
    je .kp_no_fk
    call draw_fnkey_bar
.kp_no_fk:
    pop ds
    pop ax
    push bx
    mov bl, [cs:kbd_seq_pos]
    cmp bl, [cs:kbd_seq_len]
    pop bx
    jb .ready
    sti
    mov ah, 0x01
    int 0x18
    test bh, bh                 ; BH != 0 means key ready (sets ZF accordingly)
    ret
.ready:
    push bx
    xor bh, bh
    mov bl, [cs:kbd_seq_pos]
    mov al, [cs:kbd_seq_buf + bx]
    pop bx
    mov bh, 1
    test bh, bh                 ; clear ZF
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
    push ds
    xor ax, ax
    mov ds, ax
    cmp byte [0x0711], 0
    pop ds
    je .cs_no_fk
    call draw_fnkey_bar
.cs_no_fk:
    call init_hw_cursor
    call update_hw_cursor

    pop es
    pop di
    pop cx
    pop ax
    ret

init_hw_cursor:
    push ax
    mov ax, 0x1000              ; PC-98 INT 18h: cursor blink ON
    int 0x18
    mov ah, 0x11                ; PC-98 INT 18h: cursor display ON
    int 0x18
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
    push bx
    push cx
    push si
    push di
    push ds
    push es

    ; Preserve row 24 when function key bar is visible (0000:0711 != 0)
    xor ax, ax
    mov ds, ax
    mov bx, SCREEN_COLS * (SCREEN_ROWS - 1)
    cmp byte [0x0711], 0
    je .su_rows_ok
    mov bx, SCREEN_COLS * (SCREEN_ROWS - 2)
.su_rows_ok:
    mov ax, TVRAM_CHAR
    mov ds, ax
    mov es, ax
    mov si, SCREEN_COLS * 2
    xor di, di
    mov cx, bx
    rep movsw
    mov ax, 0x0020
    mov cx, SCREEN_COLS
    rep stosw

    mov ax, TVRAM_ATTR
    mov ds, ax
    mov es, ax
    mov si, SCREEN_COLS * 2
    xor di, di
    mov cx, bx
    rep movsw
    mov ax, ATTR_WHITE
    mov cx, SCREEN_COLS
    rep stosw

    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    ret

; con_putc: AL = ASCII char (expects DS = kernel CS)
con_putc:
    push ax
    push bx
    push dx
    push di
    push es

    ; Escape sequence state machine (prevents raw ESC[>3l / ESC=&+ / ESC! output)
    mov ah, [esc_state]
    test ah, ah
    jnz .esc_handle
    cmp al, 0x1B
    jne .not_esc
    mov byte [esc_state], 1
    jmp .done_no_sync

.esc_handle:
    cmp ah, 1
    je .esc_after_1b
    cmp ah, 2
    je .esc_csi
    cmp ah, 3
    je .esc_pos_row
    ; state 4: col byte of ESC = <row> <col>
    mov byte [esc_state], 0
    sub al, 0x20
    cmp al, SCREEN_COLS
    jae .done_no_sync
    mov dl, [esc_row]
    cmp dl, SCREEN_ROWS
    jae .done_no_sync
    mov [cur_row], dl
    mov [cur_col], al
    jmp .sync
.esc_after_1b:
    cmp al, '['
    jne .esc_chk_eq
    mov byte [esc_state], 2
    mov byte [esc_csi_priv], 0
    mov byte [esc_csi_p1], 0
    mov byte [esc_csi_p2], 0
    mov byte [esc_csi_idx], 0
    jmp .done_no_sync
.esc_chk_eq:
    cmp al, '='
    jne .esc_reset
    mov byte [esc_state], 3
    jmp .done_no_sync
.esc_reset:
    mov byte [esc_state], 0
    jmp .done_no_sync
.esc_csi:
    cmp al, ';'
    je .csi_semi
    cmp al, '>'
    je .csi_priv
    cmp al, '?'
    je .csi_priv
    cmp al, '0'
    jb .csi_chk_final
    cmp al, '9'
    jbe .csi_digit
.csi_chk_final:
    cmp al, 0x40
    jb .done_no_sync
    cmp al, 0x7E
    ja .done_no_sync
    mov byte [esc_state], 0
    cmp byte [esc_csi_priv], '>'
    je .csi_priv_gt
    cmp byte [esc_csi_priv], 0
    jne .done_no_sync
    cmp al, 'H'
    je .csi_cup
    cmp al, 'f'
    je .csi_cup
    cmp al, 'J'
    je .csi_ed
    cmp al, 'K'
    je .csi_el
    cmp al, 'n'
    je .csi_dsr
    jmp .done_no_sync
.csi_semi:
    inc byte [esc_csi_idx]
    jmp .done_no_sync
.csi_priv:
    mov [esc_csi_priv], al
    jmp .done_no_sync
.csi_digit:
    sub al, '0'
    mov bl, [esc_csi_idx]
    cmp bl, 2
    jae .done_no_sync
    xor bh, bh
    mov dl, al
    mov al, [esc_csi_p1 + bx]
    mov ah, 10
    mul ah
    add al, dl
    adc ah, 0
    test ah, ah
    jz .csi_digit_store
    mov al, 255
.csi_digit_store:
    mov [esc_csi_p1 + bx], al
    jmp .done_no_sync
.csi_priv_gt:
    ; PC-98 private modes:
    ;   ESC[>1h hides function key bar, ESC[>1l shows function key bar
    ;   ESC[>5h hides cursor, ESC[>5l shows cursor
    cmp byte [esc_csi_p1], 1
    je .csi_fnkey_mode
    cmp byte [esc_csi_p1], 5
    jne .done_no_sync
    cmp al, 'h'
    je .csi_cur_off
    cmp al, 'l'
    je .csi_cur_on
    jmp .done_no_sync
.csi_fnkey_mode:
    cmp al, 'h'
    je .csi_fk_off
    cmp al, 'l'
    je .csi_fk_on
    jmp .done_no_sync
.csi_fk_off:
    push ds
    xor ax, ax
    mov ds, ax
    mov byte [0x0711], 0x00
    pop ds
    call clear_fnkey_bar
    jmp .done_no_sync
.csi_fk_on:
    push ds
    xor ax, ax
    mov ds, ax
    mov byte [0x0711], 0x01
    pop ds
    call draw_fnkey_bar
    jmp .done_no_sync
.csi_cur_off:
    mov ax, 0x1200              ; PC-98 INT 18h AH=12h: cursor OFF
    int 0x18
    jmp .done_no_sync
.csi_cur_on:
    mov ax, 0x1100              ; PC-98 INT 18h AH=11h: cursor ON
    int 0x18
    jmp .done_no_sync
.csi_cup:
    mov al, [esc_csi_p1]
    test al, al
    jz .csi_cup_r1
    dec al
    jmp .csi_cup_r_clamp
.csi_cup_r1:
    xor al, al
.csi_cup_r_clamp:
    cmp al, SCREEN_ROWS
    jb .csi_cup_r_ok
    mov al, SCREEN_ROWS - 1
.csi_cup_r_ok:
    mov [cur_row], al
    mov al, [esc_csi_p2]
    test al, al
    jz .csi_cup_c1
    dec al
    jmp .csi_cup_c_clamp
.csi_cup_c1:
    xor al, al
.csi_cup_c_clamp:
    cmp al, SCREEN_COLS
    jb .csi_cup_c_ok
    mov al, SCREEN_COLS - 1
.csi_cup_c_ok:
    mov [cur_col], al
    jmp .sync
.csi_ed:
    ; Erase in Display: ESC[2J clears full screen & homes cursor;
    ; ESC[J / ESC[0J clears from cursor to end of screen.
    cmp byte [esc_csi_p1], 2
    jne .csi_ed_0
    call clear_screen
    jmp .done_no_sync
.csi_ed_0:
    cmp byte [esc_csi_p1], 0
    jne .done_no_sync
    ; Compute DI = (cur_row * SCREEN_COLS + cur_col) * 2
    push cx
    mov al, [cur_row]
    xor ah, ah
    mov bl, SCREEN_COLS
    mul bl
    mov dl, [cur_col]
    xor dh, dh
    add ax, dx
    mov dx, ax                  ; DX = start cell index
    mov cx, SCREEN_COLS * SCREEN_ROWS
    sub cx, dx
    jbe .csi_ed_done
    shl dx, 1
    push cx
    mov ax, TVRAM_CHAR
    mov es, ax
    mov di, dx
    mov ax, 0x0020
    rep stosw
    pop cx
    mov ax, TVRAM_ATTR
    mov es, ax
    mov di, dx
    mov ax, ATTR_WHITE
    rep stosw
.csi_ed_done:
    pop cx
    jmp .done_no_sync
.csi_el:
    ; Erase in Line: ESC[K / ESC[0K clears from cursor to end of current row.
    cmp byte [esc_csi_p1], 0
    jne .done_no_sync
    push cx
    mov al, [cur_row]
    xor ah, ah
    mov bl, SCREEN_COLS
    mul bl
    mov dl, [cur_col]
    xor dh, dh
    add ax, dx
    shl ax, 1
    mov dx, ax                  ; DX = byte offset
    mov cl, SCREEN_COLS
    sub cl, [cur_col]
    jbe .csi_el_done
    xor ch, ch
    push cx
    mov ax, TVRAM_CHAR
    mov es, ax
    mov di, dx
    mov ax, 0x0020
    rep stosw
    pop cx
    mov ax, TVRAM_ATTR
    mov es, ax
    mov di, dx
    mov ax, ATTR_WHITE
    rep stosw
.csi_el_done:
    pop cx
    jmp .done_no_sync
.csi_dsr:
    cmp byte [esc_csi_p1], 6
    jne .done_no_sync
    mov byte [kbd_seq_buf + 0], 0x1B
    mov byte [kbd_seq_buf + 1], '['
    mov al, [cur_row]
    inc al
    xor ah, ah
    mov bl, 10
    div bl
    add al, '0'
    add ah, '0'
    mov [kbd_seq_buf + 2], al
    mov [kbd_seq_buf + 3], ah
    mov byte [kbd_seq_buf + 4], ';'
    mov al, [cur_col]
    inc al
    xor ah, ah
    div bl
    add al, '0'
    add ah, '0'
    mov [kbd_seq_buf + 5], al
    mov [kbd_seq_buf + 6], ah
    mov byte [kbd_seq_buf + 7], 'R'
    mov byte [kbd_seq_pos], 0
    mov byte [kbd_seq_len], 8
    jmp .done_no_sync
.esc_pos_row:
    sub al, 0x20
    mov [esc_row], al
    mov byte [esc_state], 4
    jmp .done_no_sync

.not_esc:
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
    ; Shift_JIS 2-byte kanji handling (SPEC-0006)
    cmp byte [sjis_lead], 0
    jne .sjis_emit

    cmp al, 0x81
    jb .ascii_out
    cmp al, 0x9F
    jbe .sjis_save
    cmp al, 0xE0
    jb .ascii_out
    cmp al, 0xFC
    ja .ascii_out
.sjis_save:
    mov [sjis_lead], al
    jmp .done_no_sync

.sjis_emit:
    ; Convert Shift_JIS (AH=lead, AL=trail) -> PC-98 JIS (DL=hi-20h, DH=lo)
    mov ah, [sjis_lead]
    mov byte [sjis_lead], 0
    cmp al, 0x40
    jb .ascii_out
    cmp al, 0x7F
    je .ascii_out
    cmp al, 0xFC
    ja .ascii_out

    ; hi = (lead <= 0x9F) ? (lead - 0x71)*2 + 1 : (lead - 0xB1)*2 + 1
    cmp ah, 0x9F
    jbe .hi_low
    sub ah, 0xB1
    jmp .hi_mul
.hi_low:
    sub ah, 0x71
.hi_mul:
    shl ah, 1
    inc ah
    ; lo and hi adjustment from trail
    cmp al, 0x9F
    jae .tr_hi
    cmp al, 0x80
    jae .tr_mid
    sub al, 0x1F
    jmp .tr_done
.tr_mid:
    sub al, 0x20
    jmp .tr_done
.tr_hi:
    inc ah
    sub al, 0x7E
.tr_done:
    sub ah, 0x20                ; DL = JIS hi - 0x20, DH = JIS lo
    mov dl, ah
    mov dh, al

    ; Wrap before writing if cur_col >= 79 (needs 2 cells)
    cmp byte [cur_col], SCREEN_COLS - 1
    jb .kj_pos_ok
    mov byte [cur_col], 0
    inc byte [cur_row]
    push ds
    xor bx, bx
    mov ds, bx
    mov bl, SCREEN_ROWS
    cmp byte [0x0711], 0
    pop ds
    je .kj_lim_ok
    dec bl
.kj_lim_ok:
    cmp byte [cur_row], bl
    jb .kj_pos_ok
    push dx
    call scroll_up
    pop dx
    dec bl
    mov [cur_row], bl
.kj_pos_ok:
    call calc_vram_di
    mov bx, TVRAM_CHAR
    mov es, bx
    mov [es:di], dx             ; left cell
    or dl, 0x80
    mov [es:di + 2], dx         ; right cell
    add byte [cur_col], 2
    cmp byte [cur_col], SCREEN_COLS
    jb .sync
    mov byte [cur_col], 0
    inc byte [cur_row]
    jmp .check_scroll

.ascii_out:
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
    push ds
    xor bx, bx
    mov ds, bx
    mov bl, SCREEN_ROWS
    cmp byte [0x0711], 0
    pop ds
    je .cs_lim_ok
    dec bl
.cs_lim_ok:
    cmp byte [cur_row], bl
    jb .sync
    call scroll_up
    dec bl
    mov [cur_row], bl

.sync:
    call update_hw_cursor
.done_no_sync:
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
    ; Prints DX:AX as unsigned 32-bit decimal (0..4294967295)
    push ax
    push bx
    push cx
    push dx
    push si
    mov si, dx                  ; SI:AX = current 32-bit value
    xor cx, cx
    mov bx, 10
.div_loop:
    push ax
    mov ax, si
    xor dx, dx
    div bx                      ; AX = high_q, DX = high_rem
    mov si, ax                  ; SI = new high word
    pop ax                      ; DX:AX = (high_rem << 16) | low_word
    div bx                      ; AX = low_q, DX = digit (0..9)
    push dx
    inc cx
    mov dx, si
    or dx, ax
    jnz .div_loop
.out_loop:
    pop ax
    add al, '0'
    call con_putc
    loop .out_loop
    pop si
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
    mov byte [rsearch_active], 0
    mov al, [hist_count]
    mov [hist_view], al
.loop:
    mov ah, 0x07
    int 0x21                    ; AL = ASCII, AH = PC-98 scan code
    cmp al, 0x12                ; Ctrl+R reverse history search
    je .ctrl_r
    mov byte [rsearch_active], 0
    cmp al, 0x0D
    je .done
    cmp al, 0x08
    je .bs
    cmp al, 0x09                ; TAB completion
    je .tab
    cmp ah, 0x3A                ; UP arrow
    je .hist_up
    cmp ah, 0x3D                ; DOWN arrow
    je .hist_down
    cmp ah, 0x3B                ; LEFT arrow (ignore)
    je .loop
    cmp ah, 0x3C                ; RIGHT arrow (ignore)
    je .loop
    cmp ah, 0x36                ; ROLL UP (ignore)
    je .loop
    cmp ah, 0x37                ; ROLL DOWN (ignore)
    je .loop
    cmp al, 0x20
    jb .loop
    cmp bx, CMD_MAX - 1
    jae .loop
    mov [cmd_buf + bx], al
    inc bx
    call con_putc
    jmp .loop

.tab:
    call try_tab_complete
    jmp .loop

.ctrl_r:
    cmp byte [hist_count], 0
    je .loop
    cmp byte [rsearch_active], 1
    je .rsearch_next
    ; Capture current typed line into rsearch_pat (up to 31 bytes)
    push cx
    push si
    push di
    push es
    push cs
    pop es
    mov si, cmd_buf
    mov di, rsearch_pat
    mov cx, bx
    cmp cx, 31
    jbe .rcp_ok
    mov cx, 31
.rcp_ok:
    rep movsb
    mov byte [es:di], 0
    pop es
    pop di
    pop si
    pop cx
    mov byte [rsearch_active], 1
    mov al, [hist_count]
    mov [hist_view], al
.rsearch_next:
    ; Scan backward from hist_view - 1 down to 0
    mov cl, [hist_view]
.rscan:
    test cl, cl
    jz .loop
    dec cl
    push cx
    mov al, cl
    xor ah, ah
    mov cl, HIST_STRIDE
    mul cl
    mov si, hist_buf
    add si, ax                  ; SI = hist entry
    mov di, rsearch_pat         ; DI = needle
    call substr_ci
    pop cx
    jnc .rsearch_hit
    jmp .rscan
.rsearch_hit:
    mov [hist_view], cl
    call load_hist_entry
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

; substr_ci: DS:SI = haystack (ASCIIZ), DS:DI = needle (ASCIIZ)
; Returns CF=0 if needle found in haystack (case-insensitive), CF=1 otherwise.
substr_ci:
    push ax
    push bx
    push si
    push di
    cmp byte [di], 0
    je .hit                     ; empty needle always matches
.outer:
    cmp byte [si], 0
    je .miss
    push si
    push di
.inner:
    mov ah, [di]
    test ah, ah
    jz .inner_hit
    mov al, [si]
    test al, al
    jz .inner_miss
    cmp al, 'a'
    jb .al_ok
    cmp al, 'z'
    ja .al_ok
    sub al, 32
.al_ok:
    cmp ah, 'a'
    jb .ah_ok
    cmp ah, 'z'
    ja .ah_ok
    sub ah, 32
.ah_ok:
    cmp al, ah
    jne .inner_miss
    inc si
    inc di
    jmp .inner
.inner_hit:
    pop di
    pop si
    jmp .hit
.inner_miss:
    pop di
    pop si
    inc si
    jmp .outer
.hit:
    pop di
    pop si
    pop bx
    pop ax
    clc
    ret
.miss:
    pop di
    pop si
    pop bx
    pop ax
    stc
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

    ; Drive switch command: "A:" / "B:" / "C:" (case-insensitive, already uppercased)
    cmp cx, 2
    jne .not_drv_sw
    cmp byte [tok_buf + 1], ':'
    jne .not_drv_sw
    mov al, [tok_buf]
    sub al, 'A'
    cmp al, [num_drives]
    jae .not_drv_sw
    mov dl, al
    mov ah, 0x0E
    int 0x21
    ret
.not_drv_sw:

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
    mov di, cmd_cd
    call str_eq
    je do_cd
    mov di, cmd_chdir
    call str_eq
    je do_cd
    ; Accept compact forms like "CD.." or "CD\"
    cmp word [tok_buf], 0x4443      ; "CD"
    jne .not_cd_compact
    cmp byte [tok_buf + 2], '.'
    je .cd_compact
    cmp byte [tok_buf + 2], '\'
    je .cd_compact
    cmp byte [tok_buf + 2], '/'
    je .cd_compact
.not_cd_compact:
    mov di, cmd_type
    call str_eq
    je do_type
    mov di, cmd_help
    call str_eq
    je do_help
    mov di, cmd_path
    call str_eq
    je do_path
    mov di, cmd_md
    call str_eq
    je do_mkdir
    mov di, cmd_mkdir
    call str_eq
    je do_mkdir
    mov di, cmd_rd
    call str_eq
    je do_rmdir
    mov di, cmd_rmdir
    call str_eq
    je do_rmdir
    mov di, cmd_del
    call str_eq
    je do_del
    mov di, cmd_erase
    call str_eq
    je do_del
    mov di, cmd_ren
    call str_eq
    je do_ren
    mov di, cmd_rename
    call str_eq
    je do_ren
    mov di, cmd_copy
    call str_eq
    je do_copy

    call try_exec_with_path
    jnc .done

    mov dx, msg_bad_cmd
    mov ah, 0x09
    int 0x21
.done:
    ret
.cd_compact:
    mov dx, tok_buf + 2
    mov ah, 0x3B
    int 0x21
    jnc .cd_c_ok
    mov dx, msg_inv_dir
    mov ah, 0x09
    int 0x21
.cd_c_ok:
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

do_mkdir:
    mov dx, [arg_ptr]
    mov si, dx
    cmp byte [si], 0
    je .mk_err
    mov ah, 0x39
    int 0x21
    jnc .mk_ok
.mk_err:
    mov dx, msg_dir_err
    mov ah, 0x09
    int 0x21
.mk_ok:
    ret

do_rmdir:
    mov dx, [arg_ptr]
    mov si, dx
    cmp byte [si], 0
    je .rm_err
    mov ah, 0x3A
    int 0x21
    jnc .rm_ok
.rm_err:
    mov dx, msg_inv_dir
    mov ah, 0x09
    int 0x21
.rm_ok:
    ret

do_del:
    mov dx, [arg_ptr]
    mov si, dx
    cmp byte [si], 0
    je .del_err
    mov ah, 0x41
    int 0x21
    jnc .del_ok
.del_err:
    mov dx, msg_not_found
    mov ah, 0x09
    int 0x21
.del_ok:
    ret

; split_two_args: splits [arg_ptr] by whitespace into copy_src_buf and copy_dst_buf.
; CF=1 if fewer than 2 arguments.
split_two_args:
    push es
    push cs
    pop es
    mov si, [arg_ptr]
    mov di, copy_src_buf
    mov cx, 63
.s1_skip:
    cmp byte [si], ' '
    jne .s1_cp
    inc si
    jmp .s1_skip
.s1_cp:
    lodsb
    test al, al
    jz .fail
    cmp al, ' '
    je .s1_done
    test cx, cx
    jz .s1_cp
    stosb
    dec cx
    jmp .s1_cp
.s1_done:
    mov byte [es:di], 0
.s2_skip:
    cmp byte [si], ' '
    jne .s2_chk
    inc si
    jmp .s2_skip
.s2_chk:
    cmp byte [si], 0
    je .fail
    mov di, copy_dst_buf
    mov cx, 63
.s2_cp:
    lodsb
    test al, al
    jz .s2_done
    cmp al, ' '
    je .s2_done
    test cx, cx
    jz .s2_cp
    stosb
    dec cx
    jmp .s2_cp
.s2_done:
    mov byte [es:di], 0
    pop es
    clc
    ret
.fail:
    pop es
    stc
    ret

do_ren:
    call split_two_args
    jc .ren_err
    push es
    push cs
    pop es
    mov dx, copy_src_buf
    mov di, copy_dst_buf
    mov ah, 0x56
    int 0x21
    pop es
    jnc .ren_ok
.ren_err:
    mov dx, msg_cmd_fail
    mov ah, 0x09
    int 0x21
.ren_ok:
    ret

do_copy:
    call split_two_args
    jc .cp_err
    call normalize_copy_dst
    jc .cp_err
    mov ax, 0x3D00              ; open source read-only
    mov dx, copy_src_buf
    int 0x21
    jc .cp_nf
    mov [cp_in_hdl], ax
    mov ah, 0x3C                ; create dest
    xor cx, cx
    mov dx, copy_dst_buf
    int 0x21
    jc .cp_fail_close_in
    mov [cp_out_hdl], ax
.cp_loop:
    mov bx, [cp_in_hdl]
    mov cx, 256
    mov dx, copy_io_buf
    mov ah, 0x3F
    int 0x21
    jc .cp_fail_both
    test ax, ax
    jz .cp_done
    mov cx, ax
    push ax
    mov bx, [cp_out_hdl]
    mov dx, copy_io_buf
    mov ah, 0x40
    int 0x21
    pop dx
    jc .cp_fail_both
    cmp ax, dx
    jne .cp_fail_both
    jmp .cp_loop
.cp_done:
    mov bx, [cp_out_hdl]
    mov ah, 0x3E
    int 0x21
    mov bx, [cp_in_hdl]
    mov ah, 0x3E
    int 0x21
    mov dx, msg_copied
    mov ah, 0x09
    int 0x21
    ret
.cp_fail_both:
    mov bx, [cp_out_hdl]
    mov ah, 0x3E
    int 0x21
.cp_fail_close_in:
    mov bx, [cp_in_hdl]
    mov ah, 0x3E
    int 0x21
.cp_err:
    mov dx, msg_cmd_fail
    mov ah, 0x09
    int 0x21
    ret
.cp_nf:
    mov dx, msg_not_found
    mov ah, 0x09
    int 0x21
    ret

; normalize_copy_dst: if copy_dst_buf ends with '\'/'/' or is bare drive "X:",
; append basename of copy_src_buf. Returns CF=1 on empty basename or overflow.
normalize_copy_dst:
    push ax
    push bx
    push cx
    push si
    push di

    ; Find end of copy_dst_buf and track DBCS-safe last byte
    mov si, copy_dst_buf
    xor cx, cx                  ; length
    xor ah, ah                  ; last ASCII char (0 if DBCS trail byte)
.ncd_scan:
    mov al, [si]
    test al, al
    jz .ncd_scan_done
    inc si
    inc cx
    cmp al, 0x81
    jb .ncd_asc
    cmp al, 0x9F
    jbe .ncd_dbcs
    cmp al, 0xE0
    jb .ncd_asc
    cmp al, 0xFC
    ja .ncd_asc
.ncd_dbcs:
    mov ah, 0
    mov al, [si]
    test al, al
    jz .ncd_scan_done
    inc si
    inc cx
    jmp .ncd_scan
.ncd_asc:
    mov ah, al
    jmp .ncd_scan
.ncd_scan_done:
    test cx, cx
    jz .ncd_fail
    cmp ah, '\'
    je .ncd_append
    cmp ah, '/'
    je .ncd_append
    cmp cx, 2
    jne .ncd_ok
    cmp ah, ':'
    jne .ncd_ok
.ncd_append:
    ; Locate basename of copy_src_buf (after last '\', '/', or ':')
    mov si, copy_src_buf
    mov bx, si
.ncd_base:
    mov al, [si]
    test al, al
    jz .ncd_base_done
    cmp al, 0x81
    jb .ncd_base_asc
    cmp al, 0x9F
    jbe .ncd_base_dbcs
    cmp al, 0xE0
    jb .ncd_base_asc
    cmp al, 0xFC
    ja .ncd_base_asc
.ncd_base_dbcs:
    inc si
    cmp byte [si], 0
    jz .ncd_base_done
    inc si
    jmp .ncd_base
.ncd_base_asc:
    inc si
    cmp al, '\'
    je .ncd_upd_base
    cmp al, '/'
    je .ncd_upd_base
    cmp al, ':'
    jne .ncd_base
.ncd_upd_base:
    mov bx, si
    jmp .ncd_base
.ncd_base_done:
    cmp byte [bx], 0
    je .ncd_fail
    ; Append copy_src_buf[bx..] to copy_dst_buf[cx..] (max 63 chars + NUL)
    mov di, copy_dst_buf
    add di, cx
    mov si, bx
.ncd_cp:
    lodsb
    test al, al
    jz .ncd_cp_done
    cmp cx, 63
    jae .ncd_fail
    mov [di], al
    inc di
    inc cx
    jmp .ncd_cp
.ncd_cp_done:
    mov byte [di], 0
.ncd_ok:
    clc
    jmp .ncd_out
.ncd_fail:
    stc
.ncd_out:
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    ret

do_cd:
    mov si, [arg_ptr]
    cmp byte [si], 0
    jne .cd_set
    ; No argument: print "<drv>:\<cwd>\r\n"
    mov al, [cur_drive]
    add al, 'A'
    call con_putc
    mov al, ':'
    call con_putc
    mov al, '\'
    call con_putc
    call get_cwd_path_si
    call print_asciiz
    call print_crlf
    ret
.cd_set:
    mov dx, si
    mov ah, 0x3B
    int 0x21
    jnc .cd_ok
    mov dx, msg_inv_dir
    mov ah, 0x09
    int 0x21
.cd_ok:
    ret

do_dir:
    ; Save current drive, parse /W and /P switches, and handle optional "A:" / "B:" and/or path
    mov byte [dir_filter_on], 0
    mov byte [dir_wide_on], 0
    mov byte [dir_pause_on], 0
    mov byte [dir_col_cnt], 0
    mov byte [dir_line_cnt], 1
    mov al, [cur_drive]
    mov [dir_saved_drv], al
    ; Copy [arg_ptr] into dir_arg_buf while stripping /W and /P switches
    push es
    push cs
    pop es
    mov si, [arg_ptr]
    mov di, dir_arg_buf
    mov cx, 63
.dir_sw_loop:
    mov al, [si]
    test al, al
    jz .dir_sw_done
    cmp al, ' '
    je .dir_sw_skip_sp
    cmp al, '/'
    jne .dir_sw_copy
    mov ah, [si + 1]
    cmp ah, 'a'
    jb .dir_sw_uc
    cmp ah, 'z'
    ja .dir_sw_uc
    sub ah, 32
.dir_sw_uc:
    cmp ah, 'W'
    je .dir_sw_set_w
    cmp ah, 'P'
    je .dir_sw_set_p
    jmp .dir_sw_copy
.dir_sw_set_w:
    mov byte [dir_wide_on], 1
    add si, 2
    jmp .dir_sw_loop
.dir_sw_set_p:
    mov byte [dir_pause_on], 1
    add si, 2
    jmp .dir_sw_loop
.dir_sw_skip_sp:
    inc si
    jmp .dir_sw_loop
.dir_sw_copy:
    lodsb
    stosb
    dec cx
    jz .dir_sw_done
    jmp .dir_sw_loop
.dir_sw_done:
    mov byte [es:di], 0
    pop es
    mov si, dir_arg_buf
    cmp byte [si], 0
    je .dir_drv_ok
    cmp byte [si + 1], ':'
    jne .dir_drv_ok
    mov al, [si]
    cmp al, 'a'
    jb .dir_uc
    cmp al, 'z'
    ja .dir_uc
    sub al, 32
.dir_uc:
    sub al, 'A'
    cmp al, [num_drives]
    jae .dir_bad_drv
    mov [cur_drive], al
    add si, 2
    jmp .dir_drv_ok
.dir_bad_drv:
    mov dx, msg_bad_drive
    mov ah, 0x09
    int 0x21
    ret
.dir_drv_ok:
    push si
    call load_fat_and_root
    pop si
    jc .dir_err

    ; Determine target directory cluster and display path in tmp_dir_path
    cmp byte [si], 0
    jne .dir_resolve
    call get_cwd_cl_ax
    mov [dir_scan_cl], ax
    ; Copy current cwd_path into tmp_dir_path for header
    push es
    push cs
    pop es
    call get_cwd_path_si
    mov di, tmp_dir_path
.dir_cp_cwd:
    lodsb
    stosb
    test al, al
    jnz .dir_cp_cwd
    pop es
    jmp .dir_hdr
.dir_resolve:
    call resolve_dir_path
    jnc .dir_res_ok
    ; Not a directory: try splitting into parent directory + file pattern
    push es
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.dir_cp_raw:
    lodsb
    stosb
    test al, al
    jz .dir_cp_raw_done
    loop .dir_cp_raw
    mov byte [es:di], 0
.dir_cp_raw_done:
    pop es
    call split_dir_and_pat
    cmp byte [si], 0
    je .dir_inv
    push si
    cmp byte [has_dir_part], 0
    je .dir_use_cwd
    mov si, dir_part_buf
    call resolve_dir_path
    jc .dir_inv_pop
    jmp .dir_got_parent
.dir_use_cwd:
    call get_cwd_cl_ax
    mov [tmp_dir_cl], ax
    push es
    push cs
    pop es
    call get_cwd_path_si
    mov di, tmp_dir_path
.dir_cp_cwd2:
    lodsb
    stosb
    test al, al
    jnz .dir_cp_cwd2
    pop es
.dir_got_parent:
    mov [dir_scan_cl], ax
    pop si
    mov di, ext_empty
    call parse_sfn_name
    push es
    push cs
    pop es
    mov si, sfn_buf
    mov di, dir_filter_sfn
    mov cx, 11
    rep movsb
    pop es
    mov byte [dir_filter_on], 1
    jmp .dir_hdr
.dir_inv_pop:
    pop si
.dir_inv:
    mov dx, msg_inv_dir
    mov ah, 0x09
    int 0x21
    jmp .dir_restore
.dir_res_ok:
    mov [dir_scan_cl], ax
.dir_hdr:
    mov al, [cur_drive]
    add al, 'A'
    mov [msg_dir_hdr + 13], al
    mov dx, msg_dir_hdr_np
    mov ah, 0x09
    int 0x21
    mov al, [cur_drive]
    add al, 'A'
    call con_putc
    mov al, ':'
    call con_putc
    mov al, '\'
    call con_putc
    mov si, tmp_dir_path
    call print_asciiz
    call print_crlf

    mov byte [lfn_active], 0
    mov word [dir_file_cnt], 0
    mov word [dir_total_lo], 0
    mov word [dir_total_hi], 0
    xor bx, bx                  ; entry index
    push es
.entry_loop:
    mov ax, [dir_scan_cl]
    call dir_read_entry
    jc .dir_done
    ; dir_read_entry returns ES:SI; adapt to ES:BX convention for LFN helpers
    push bx
    mov bx, si
    mov al, [es:bx]
    test al, al
    jz .dir_done_pop
    cmp al, 0xE5
    je .reset_next_pop
    mov al, [es:bx + 11]
    cmp al, 0x0F                ; VFAT LFN entry
    je .handle_lfn_pop
    test al, 0x08               ; volume label
    jnz .reset_next_pop

    cmp byte [dir_filter_on], 0
    je .dir_match_ok
    push cx
    push si
    push di
    mov si, dir_filter_sfn
    mov di, bx
    mov cx, 11
.dir_flt_cmp:
    lodsb
    cmp al, '?'
    je .dir_flt_next
    cmp al, [es:di]
    jne .dir_flt_no
.dir_flt_next:
    inc di
    loop .dir_flt_cmp
    pop di
    pop si
    pop cx
    jmp .dir_match_ok
.dir_flt_no:
    pop di
    pop si
    pop cx
    jmp .reset_next_pop
.dir_match_ok:
    cmp byte [dir_wide_on], 0
    jne .dir_wide_entry

    ; Save and print 11-byte 8.3 name
    push si
    mov cx, 11
.name_loop:
    mov al, [es:si]
    call con_putc
    inc si
    loop .name_loop
    pop si
    mov al, ' '
    call con_putc
    call con_putc
    test byte [es:bx + 11], 0x10
    jnz .print_dir_tag
    mov ax, [es:bx + 28]        ; file size 32-bit DX:AX
    mov dx, [es:bx + 30]
    inc word [dir_file_cnt]
    add [dir_total_lo], ax
    adc [dir_total_hi], dx
    call print_u32_dec
    jmp .after_size
.print_dir_tag:
    mov dx, msg_dir_tag
    mov ah, 0x09
    int 0x21
.after_size:

    ; If we have a valid matching LFN sequence, append it!
    cmp byte [lfn_active], 0
    je .no_lfn
    cmp byte [lfn_expect_seq], 0
    jne .no_lfn
    call calc_sfn_checksum_es_bx
    cmp al, [lfn_csum]
    jne .no_lfn
    mov al, ' '
    call con_putc
    call con_putc
    mov si, lfn_buf
    call print_asciiz
.no_lfn:
    call print_crlf
    call .dir_maybe_pause
    mov byte [lfn_active], 0
    pop bx
    inc bx
    jmp .entry_loop

.dir_wide_entry:
    ; Wide format: 5 columns of 16 chars (dirs: "[NAME       ]   ", files: "NAME            ")
    test byte [es:bx + 11], 0x10
    jnz .dir_wide_is_dir
    mov ax, [es:bx + 28]
    mov dx, [es:bx + 30]
    inc word [dir_file_cnt]
    add [dir_total_lo], ax
    adc [dir_total_hi], dx
    push si
    mov cx, 11
.dw_fname:
    mov al, [es:si]
    call con_putc
    inc si
    loop .dw_fname
    pop si
    mov cx, 4
.dw_fpad:
    mov al, ' '
    call con_putc
    loop .dw_fpad
    jmp .dir_wide_end
.dir_wide_is_dir:
    mov al, '['
    call con_putc
    push si
    mov cx, 11
.dw_dname:
    mov al, [es:si]
    call con_putc
    inc si
    loop .dw_dname
    pop si
    mov al, ']'
    call con_putc
    mov cx, 2
.dw_dpad:
    mov al, ' '
    call con_putc
    loop .dw_dpad
.dir_wide_end:
    inc byte [dir_col_cnt]
    cmp byte [dir_col_cnt], 5
    jb .dir_wide_nocr
    mov byte [dir_col_cnt], 0
    call print_crlf
    call .dir_maybe_pause
.dir_wide_nocr:
    mov byte [lfn_active], 0
    pop bx
    inc bx
    jmp .entry_loop

.dir_maybe_pause:
    cmp byte [dir_pause_on], 0
    je .dmp_ret
    inc byte [dir_line_cnt]
    cmp byte [dir_line_cnt], 23
    jb .dmp_ret
    mov byte [dir_line_cnt], 0
    push ax
    push dx
    mov dx, msg_dir_pause
    mov ah, 0x09
    int 0x21
    call kbd_getc
    call print_crlf
    pop dx
    pop ax
.dmp_ret:
    ret

.handle_lfn_pop:
    call parse_lfn_entry_es_bx
    pop bx
    inc bx
    jmp .entry_loop

.reset_next_pop:
    mov byte [lfn_active], 0
    pop bx
    inc bx
    jmp .entry_loop
.dir_done_pop:
    pop bx
.dir_done:
    pop es
    cmp byte [dir_wide_on], 0
    je .dir_summary
    cmp byte [dir_col_cnt], 0
    je .dir_summary
    call print_crlf
.dir_summary:
    ; Print file count & total bytes
    mov ax, [dir_file_cnt]
    xor dx, dx
    call print_u32_dec
    mov dx, msg_dir_files
    mov ah, 0x09
    int 0x21
    mov ax, [dir_total_lo]
    mov dx, [dir_total_hi]
    call print_u32_dec
    mov dx, msg_dir_bytes
    mov ah, 0x09
    int 0x21
    ; Print free bytes via INT 21h AH=36h (DL = cur_drive + 1)
    mov dl, [cur_drive]
    inc dl
    mov ah, 0x36
    int 0x21
    cmp ax, 0xFFFF
    je .dir_restore
    mul cx                      ; AX = cluster_bytes (512..32768)
    mul bx                      ; DX:AX = free_bytes (32-bit)
    call print_u32_dec
    mov dx, msg_dir_free
    mov ah, 0x09
    int 0x21
    jmp .dir_restore
.dir_err:
    mov dx, msg_disk_err
    mov ah, 0x09
    int 0x21
.dir_restore:
    mov al, [dir_saved_drv]
    mov [cur_drive], al
    add al, 'A'
    mov [msg_dir_hdr + 13], al
    ret

; parse_lfn_entry_es_bx: ES:BX -> 32-byte LFN dir entry (DS = kernel CS)
parse_lfn_entry_es_bx:
    push ax
    push bx
    push cx
    push dx
    push si
    push di

    mov al, [es:bx]             ; sequence byte
    test al, 0x40               ; last logical entry (first on disk)?
    jz .cont
    and al, 0x3F
    cmp al, 1
    jb .invalid
    cmp al, 20
    ja .invalid
    mov [lfn_csum], al          ; temp? no, store checksum right after
    mov ah, [es:bx + 13]
    mov [lfn_csum], ah
    mov [lfn_expect_seq], al
    mov byte [lfn_active], 1
    ; Clear lfn_buf (261 bytes)
    push es
    push ds
    pop es
    mov di, lfn_buf
    mov cx, 261
    xor al, al
    rep stosb
    pop es
    jmp .check_seq

.cont:
    cmp byte [lfn_active], 0
    je .invalid
    mov ah, [es:bx + 13]
    cmp ah, [lfn_csum]
    jne .invalid
    cmp al, [lfn_expect_seq]
    jne .invalid

.check_seq:
    ; base = (seq - 1) * 13
    mov al, [lfn_expect_seq]
    dec al
    xor ah, ah
    mov cl, 13
    mul cl
    mov di, lfn_buf
    add di, ax

    ; Copy 13 UTF-16LE chars using slot offset table
    mov si, lfn_slot_offs
    mov cx, 13
.slot_loop:
    lodsb
    xor ah, ah
    push bx
    add bx, ax
    mov dx, [es:bx]             ; UTF-16LE char
    pop bx
    cmp dx, 0x0000
    je .slot_nul
    cmp dx, 0xFFFF
    je .slot_skip
    cmp dx, 0x0080
    jae .non_ascii
    mov [di], dl
    jmp .slot_skip
.non_ascii:
    mov byte [di], '?'
    jmp .slot_skip
.slot_nul:
    mov byte [di], 0
.slot_skip:
    inc di
    loop .slot_loop

    dec byte [lfn_expect_seq]
    jmp .done

.invalid:
    mov byte [lfn_active], 0
.done:
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; calc_sfn_checksum_es_bx: ES:BX -> 11-byte SFN, returns checksum in AL
calc_sfn_checksum_es_bx:
    push bx
    push cx
    xor ax, ax                  ; AL = sum
    mov cx, 11
.loop:
    mov ah, al
    shr al, 1
    test ah, 1
    jz .no_carry
    or al, 0x80
.no_carry:
    add al, [es:bx]
    inc bx
    loop .loop
    pop cx
    pop bx
    ret

load_fat_and_root:
    mov al, [cs:cur_drive]
    cmp al, [cs:fat_root_cached_drv]
    jne .reload
    ; HDD (non-removable): trust cached metadata
    call is_cur_hdd
    je .hit
    ; FDD (removable): if cache is clean, reload so disk swaps are detected immediately
    cmp byte [cs:fat_dirty_mask], 0
    jne .hit
    cmp word [cs:root_dirty_mask], 0
    jne .hit
    jmp .do_reload
.hit:
    clc
    ret
.reload:
    ; Flush any dirty FAT/ROOT metadata belonging to the previously cached drive
    cmp byte [cs:fat_root_cached_drv], 0xFF
    je .do_reload
    cmp byte [cs:fat_dirty_mask], 0
    jne .flush_prev
    cmp word [cs:root_dirty_mask], 0
    jne .flush_prev
    cmp byte [cs:hdd_fat_sec_dirty], 0
    je .do_reload
.flush_prev:
    push ax
    mov al, [cs:cur_drive]
    push ax
    mov al, [cs:fat_root_cached_drv]
    mov [cs:cur_drive], al
    call flush_dirty_meta
    pop ax
    mov [cs:cur_drive], al
    pop ax
    jc .err
.do_reload:
    call lseek_cache_inv
    mov byte [cs:fat_root_cached_drv], 0xFF
    mov byte [cs:fat_dirty_mask], 0
    mov word [cs:root_dirty_mask], 0
    mov word [cs:tmp_cache_cl], 0
    mov word [cs:alloc_hint_cl], 2
    call sync_hdd_for_cur
    call is_cur_hdd
    je .reload_hdd
    ; FDD: probe 3-mode media geometry (1.2MB 2HD / 1.44MB / 2DD) from BPB
    call fdd_probe_cur
    jc .err
    mov word [cs:fdd_fat_cached], 0xFFFF
    mov byte [cs:fdd_fat_dirty], 0
    ; Load full FAT when it fits in FAT_SEG (2048B: <=2x1024B or <=4x512B),
    ; otherwise use on-demand 2-sector sliding window in next/set_fat12_cluster.
    cmp word [cs:fdd_bps], 1024
    je .fdd_chk_f1024
    cmp word [cs:fdd_fat_secs], 4
    ja .fdd_load_root
    jmp .fdd_load_fat
.fdd_chk_f1024:
    cmp word [cs:fdd_fat_secs], 2
    ja .fdd_load_root
.fdd_load_fat:
    mov ax, [cs:fdd_fat_lba]
    mov cx, [cs:fdd_fat_secs]
    mov dx, FAT_SEG
    call fd_read_sectors
    jc .err
.fdd_load_root:
    mov ax, [cs:fdd_root_lba]
    mov cx, [cs:fdd_root_secs]
    cmp word [cs:fdd_bps], 1024
    je .fdd_rcap_1024
    cmp cx, 12                  ; ROOT_SEG = 6144B = 12 x 512B
    jbe .fdd_rcap_ok
    mov cx, 12
    jmp .fdd_rcap_ok
.fdd_rcap_1024:
    cmp cx, 6                   ; ROOT_SEG = 6144B = 6 x 1024B
    jbe .fdd_rcap_ok
    mov cx, 6
.fdd_rcap_ok:
    mov dx, ROOT_SEG
    call fd_read_sectors
    jc .err
    jmp .cached
.reload_hdd:
    ; FAT16 uses FAT_SEG as a 512B single-sector on-demand cache (SPEC-0030 Stage 2)
    mov word [cs:hdd_fat_cached_sec], 0xFFFF
    mov byte [cs:hdd_fat_sec_dirty], 0
    mov ax, [cs:disk_root_lba]
    mov cx, [cs:disk_root_secs]
    mov dx, ROOT_SEG
    call fd_read_sectors
    jc .err
.cached:
    mov al, [cs:cur_drive]
    mov [cs:fat_root_cached_drv], al
    clc
.err:
    ret

; parse_sfn_name: DS:SI -> ASCII name (space/NUL terminated),
;                 DS:DI -> default 3-char ext (e.g. "COM" or "")
;                 writes 11-byte space-padded uppercase name to sfn_buf
parse_sfn_name:
    push ax
    push bx
    push cx
    push si
    push di

    ; Fill sfn_buf with spaces
    push di
    mov bx, sfn_buf
    mov cx, 11
.clr:
    mov byte [bx], ' '
    inc bx
    loop .clr
    pop di

    xor cx, cx                  ; base count (max 8)
    xor ah, ah                  ; saw_dot = 0
.loop:
    lodsb
    test al, al
    jz .after
    cmp al, ' '
    je .loop                    ; skip space-padded 8.3 names (e.g. "INCLUDE .ZIP")
    cmp al, '.'
    jne .not_dot
    mov ah, 1
    xor cx, cx                  ; ext count (max 3)
    jmp .loop
.not_dot:
    cmp al, 'a'
    jb .up_ok
    cmp al, 'z'
    ja .up_ok
    sub al, 32
.up_ok:
    test ah, ah
    jnz .ext_ch
    cmp cx, 8
    jae .loop
    mov bx, sfn_buf
    add bx, cx
    mov [bx], al
    inc cx
    jmp .loop
.ext_ch:
    cmp cx, 3
    jae .loop
    mov bx, sfn_buf + 8
    add bx, cx
    mov [bx], al
    inc cx
    jmp .loop

.after:
    test ah, ah
    jnz .done
    ; No dot supplied: copy default ext from DI
    mov bx, sfn_buf + 8
    mov cx, 3
.def_ext:
    mov al, [di]
    test al, al
    jz .done
    mov [bx], al
    inc di
    inc bx
    loop .def_ext
.done:
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    ret

; ============================================================================
; VFAT LFN Multi-Entry Create / Open / Delete Helpers (SPEC-0033)
; ============================================================================

; lfn_copy_input: copies caller DS:SI ASCIIZ into CS:lfn_in_buf (stripping optional "X:\" prefix)
lfn_copy_input:
    push ax
    push cx
    push si
    push di
    push es
    push cs
    pop es
    ; Skip optional drive prefix "X:"
    cmp byte [si + 1], ':'
    jne .chk_sl
    add si, 2
.chk_sl:
    cmp byte [si], '\'
    je .skip_sl
    cmp byte [si], '/'
    jne .copy
.skip_sl:
    inc si
.copy:
    mov di, lfn_in_buf
    mov cx, 255
.cp_l:
    lodsb
    stosb
    test al, al
    jz .cp_ok
    loop .cp_l
    mov byte [es:di], 0
.cp_ok:
    pop es
    pop di
    pop si
    pop cx
    pop ax
    ret

; lfn_is_long_name: inspects CS:lfn_in_buf -> CF=1 if exceeds 8.3 (or has spaces / multiple dots)
lfn_is_long_name:
    push ax
    push bx
    push cx
    push si
    push ds
    push cs
    pop ds
    mov si, lfn_in_buf
    xor cx, cx                  ; current component len
    xor bh, bh                  ; dot count
.il_loop:
    lodsb
    test al, al
    jz .il_end
    cmp al, ' '
    je .is_long
    cmp al, '.'
    jne .il_char
    inc bh
    cmp bh, 1
    ja .is_long
    cmp cx, 8
    ja .is_long
    xor cx, cx
    jmp .il_loop
.il_char:
    inc cx
    test bh, bh
    jz .il_base
    cmp cx, 3
    ja .is_long
    jmp .il_loop
.il_base:
    cmp cx, 8
    ja .is_long
    jmp .il_loop
.il_end:
    clc
    jmp .il_ret
.is_long:
    stc
.il_ret:
    pop ds
    pop si
    pop cx
    pop bx
    pop ax
    ret

; lfn_calc_csum: computes FAT VFAT checksum of 11-byte SFN at CS:sfn_buf -> AL
lfn_calc_csum:
    push bx
    push cx
    push si
    mov si, sfn_buf
    mov cx, 11
    xor al, al
.cs_loop:
    ror al, 1
    add al, [cs:si]
    inc si
    loop .cs_loop
    pop si
    pop cx
    pop bx
    ret

; lfn_eq_ci: case-insensitive compare CS:lfn_in_buf vs CS:lfn_buf -> ZF=1 if equal
lfn_eq_ci:
    push ax
    push si
    push di
    mov si, lfn_in_buf
    mov di, lfn_buf
.eq_loop:
    mov al, [cs:si]
    mov ah, [cs:di]
    cmp al, 'a'
    jb .a_ok
    cmp al, 'z'
    ja .a_ok
    sub al, 32
.a_ok:
    cmp ah, 'a'
    jb .b_ok
    cmp ah, 'z'
    ja .b_ok
    sub ah, 32
.b_ok:
    cmp al, ah
    jne .ne
    test al, al
    jz .eq
    inc si
    inc di
    jmp .eq_loop
.eq:
    xor ax, ax                  ; ZF=1
    jmp .eq_out
.ne:
    or ax, 1                    ; ZF=0
.eq_out:
    pop di
    pop si
    pop ax
    ret

; lfn_find_by_name: searches root (0..disk_root_entries-1) for CS:lfn_in_buf using preceding 0x0F LFN entries.
; Output: CF=0 -> AX = sfn_idx, BX = first_lfn_idx, DX = size_lo, [last_found_dir_idx] = sfn_idx
;         CF=1 -> not found
lfn_find_by_name:
    push cx
    push si
    push di
    push es
    xor bx, bx                  ; BX = current root slot index
    mov word [cs:lfn_start_idx], 0xFFFF
    mov byte [cs:lfn_have_buf], 0
.f_loop:
    xor ax, ax
    call dir_read_entry         ; ES:SI -> 32B entry
    jc .f_not_found
    mov di, si                  ; ES:DI -> 32B entry
    mov al, [es:di]
    test al, al
    jz .f_not_found
    cmp al, 0xE5
    je .f_reset
    mov al, [es:di + 11]
    cmp al, 0x0F
    jne .f_sfn
    ; LFN entry
    mov al, [es:di]
    test al, 0x40
    jz .f_lfn_cont
    ; Start of a new LFN sequence
    mov [cs:lfn_start_idx], bx
    push ds
    push es
    push di
    push cs
    pop ds
    push cs
    pop es
    mov di, lfn_buf
    mov cx, 260
    xor al, al
    rep stosb
    pop di
    pop es
    pop ds
    mov al, [es:di + 13]
    mov [cs:lfn_wr_csum], al
    mov byte [cs:lfn_have_buf], 1
.f_lfn_cont:
    cmp byte [cs:lfn_have_buf], 1
    jne .f_next
    ; Extract ordinal (1..20) -> base char index = (ord - 1) * 13
    mov al, [es:di]
    and al, 0x3F
    test al, al
    jz .f_next
    dec al
    push bx
    mov bl, 13
    mul bl
    pop bx
    mov si, ax                  ; SI = base char index in lfn_buf
    ; Copy 5 + 6 + 2 UTF-16LE low bytes
    call lfn_extract_13
    jmp .f_next
.f_sfn:
    test al, 0x08               ; skip volume label
    jnz .f_reset
    cmp byte [cs:lfn_have_buf], 1
    jne .f_reset
    ; Copy SFN 11 bytes into CS:sfn_buf to verify checksum
    push cx
    push si
    push di
    push ds
    push es
    mov si, di
    push es
    pop ds
    push cs
    pop es
    mov di, sfn_buf
    mov cx, 11
    rep movsb
    pop es
    pop ds
    pop di
    pop si
    pop cx
    call lfn_calc_csum
    cmp al, [cs:lfn_wr_csum]
    jne .f_reset
    call lfn_eq_ci
    jne .f_reset
    ; Found match!
    mov [cs:last_found_dir_idx], bx
    mov ax, bx                  ; AX = sfn_idx
    mov bx, [cs:lfn_start_idx]  ; BX = first_lfn_idx
    mov dx, [es:di + 28]        ; size_lo
    clc
    jmp .f_ret
.f_reset:
    mov word [cs:lfn_start_idx], 0xFFFF
    mov byte [cs:lfn_have_buf], 0
.f_next:
    inc bx
    jmp .f_loop
.f_not_found:
    stc
.f_ret:
    pop es
    pop di
    pop si
    pop cx
    ret

; lfn_extract_13: ES:DI = 32B LFN entry, SI = char offset in CS:lfn_buf
lfn_extract_13:
    push ax
    push bx
    push cx
    push si
    push di
    ; 5 chars at +1
    mov cx, 5
    lea bx, [di + 1]
.e1:
    mov al, [es:bx]
    mov [cs:lfn_buf + si], al
    inc si
    add bx, 2
    loop .e1
    ; 6 chars at +14
    mov cx, 6
    lea bx, [di + 14]
.e2:
    mov al, [es:bx]
    mov [cs:lfn_buf + si], al
    inc si
    add bx, 2
    loop .e2
    ; 2 chars at +28
    mov cx, 2
    lea bx, [di + 28]
.e3:
    mov al, [es:bx]
    mov [cs:lfn_buf + si], al
    inc si
    add bx, 2
    loop .e3
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    ret

; lfn_make_sfn_alias: generates 8.3 alias XXXXXX~1.EXT into CS:sfn_buf from CS:lfn_in_buf
lfn_make_sfn_alias:
    push ax
    push bx
    push cx
    push si
    push di
    push ds
    push es
    push cs
    pop ds
    push cs
    pop es
    ; Fill sfn_buf with spaces
    mov di, sfn_buf
    mov cx, 11
    mov al, ' '
    rep stosb
    ; Copy up to 6 uppercase non-space/non-dot base chars
    mov si, lfn_in_buf
    mov di, sfn_buf
    xor cx, cx
.mb_loop:
    lodsb
    test al, al
    jz .mb_tilde
    cmp al, '.'
    je .mb_tilde
    cmp al, ' '
    je .mb_loop
    cmp al, 'a'
    jb .mb_ok
    cmp al, 'z'
    ja .mb_ok
    sub al, 32
.mb_ok:
    cmp cx, 6
    jae .mb_loop
    stosb
    inc cx
    jmp .mb_loop
.mb_tilde:
    mov byte [sfn_buf + 6], '~'
    mov byte [sfn_buf + 7], '1'
    ; Find last dot for extension
    mov si, lfn_in_buf
    xor bx, bx
.me_scan:
    lodsb
    test al, al
    jz .me_have
    cmp al, '.'
    jne .me_scan
    mov bx, si
    jmp .me_scan
.me_have:
    test bx, bx
    jz .me_done
    mov si, bx
    mov di, sfn_buf + 8
    mov cx, 3
.me_copy:
    lodsb
    test al, al
    jz .me_done
    cmp al, 'a'
    jb .me_ok
    cmp al, 'z'
    ja .me_ok
    sub al, 32
.me_ok:
    stosb
    loop .me_copy
.me_done:
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    ret

; lfn_find_contig_slots: AL = count (1..21) -> CF=0, AX = start slot index in root (0..disk_root_entries-1)
lfn_find_contig_slots:
    push bx
    push cx
    push dx
    push si
    push es
    xor ah, ah
    mov dx, ax                  ; DX = needed contiguous count
    xor bx, bx                  ; BX = candidate start slot
    xor cx, cx                  ; CX = run length
    xor si, si                  ; SI = current slot
.cs_loop:
    push bx
    push si
    xor ax, ax
    mov bx, si
    call dir_read_entry         ; ES:SI -> 32B entry
    mov al, 0xFF                ; placeholder if CF=1
    jc .cs_end
    mov al, [es:si]
.cs_end:
    pop si
    pop bx
    jc .cs_fail
    test al, al
    jz .cs_free
    cmp al, 0xE5
    je .cs_free
    xor cx, cx
    inc si
    mov bx, si
    jmp .cs_loop
.cs_free:
    test cx, cx
    jnz .cs_inc
    mov bx, si
.cs_inc:
    inc cx
    cmp cx, dx
    jae .cs_ok
    inc si
    jmp .cs_loop
.cs_ok:
    mov ax, bx
    clc
    jmp .cs_ret
.cs_fail:
    stc
.cs_ret:
    pop es
    pop si
    pop dx
    pop cx
    pop bx
    ret

; lfn_put_utf16: writes char index SI from CS:lfn_in_buf (len=[lfn_in_len]) to ES:BX
lfn_put_utf16:
    cmp si, [cs:lfn_in_len]
    jb .ch
    je .nul
    mov word [es:bx], 0xFFFF
    ret
.nul:
    mov word [es:bx], 0x0000
    ret
.ch:
    push ax
    xor ah, ah
    mov al, [cs:lfn_in_buf + si]
    mov [es:bx], ax
    pop ax
    ret

; lfn_try_open_create: DS:SI=path, DX=action (01h/10h/11h/12h), CX=attr
; Returns: ZF=0 if NOT a long name (caller falls through to SFN path)
;          ZF=1 if handled (CF=0 success with AX=handle, CX=action_taken; CF=1 error AX=code)
lfn_try_open_create:
    call lfn_copy_input
    call lfn_is_long_name
    jc .is_lfn
    ; Not a long name -> return ZF=0
    or ax, 1
    ret
.is_lfn:
    push bx
    push dx
    push si
    push di
    push ds
    push es
    mov [cs:lfn_action], dx
    mov [cs:lfn_attr], cl
    push cs
    pop ds
    call load_fat_and_root
    jc .err_io
    ; Compute length of lfn_in_buf
    mov si, lfn_in_buf
    xor cx, cx
.len_l:
    cmp byte [si], 0
    je .len_done
    inc si
    inc cx
    jmp .len_l
.len_done:
    mov [lfn_in_len], cx
    call lfn_find_by_name
    jc .not_exist
    ; Exists! AX = sfn_idx, DX = size_lo
    cmp word [lfn_action], 0x0010
    je .err_exists
    mov di, ax                  ; DI = sfn_idx
    ; Open existing handle (0..disk_root_entries-1)
    xor ax, ax
    mov bx, di
    call dir_read_entry         ; ES:SI -> SFN entry
    jc .err_io
    mov ax, [es:si + 26]        ; first_cluster
    mov dx, [es:si + 28]        ; size_lo
    call lfn_alloc_handle
    jc .err_too_many
    mov cx, 1                   ; action_taken = opened
    jmp .ok

.not_exist:
    cmp word [lfn_action], 0x0001
    je .err_not_found
    ; Create new VFAT LFN entries + SFN entry
    call lfn_make_sfn_alias
    call lfn_calc_csum
    mov [lfn_wr_csum], al
    ; n_lfn = (len + 12) / 13
    mov ax, [lfn_in_len]
    add ax, 12
    xor dx, dx
    mov bx, 13
    div bx                      ; AX = n_lfn (1..20)
    mov [lfn_n_ent], ax
    inc ax                      ; total slots = n_lfn + 1
    call lfn_find_contig_slots
    jc .err_too_many
    mov [lfn_base_slot], ax

    ; Write LFN entries in reverse order: k = n_lfn down to 1
    mov dx, [lfn_n_ent]         ; DX = ordinal (n_lfn..1)
    mov di, [lfn_base_slot]     ; DI = current root slot
.wr_lfn_loop:
    test dx, dx
    jz .wr_sfn
    push dx
    push di
    xor ax, ax
    mov bx, di
    call dir_read_entry         ; ES:SI -> 32B slot (ROOT_SEG or TMP_SEG)
    jc .wr_lfn_err
    mov bx, si
    mov al, dl
    cmp dx, [lfn_n_ent]
    jne .not_last_ord
    or al, 0x40                 ; last logical entry marker
.not_last_ord:
    mov [es:bx + 0], al
    mov byte [es:bx + 11], 0x0F ; VFAT LFN attribute
    mov byte [es:bx + 12], 0x00
    mov al, [lfn_wr_csum]
    mov [es:bx + 13], al
    mov word [es:bx + 26], 0x0000
    ; Base char index = (ord - 1) * 13
    mov ax, dx
    dec ax
    mov cl, 13
    mul cl
    mov si, ax
    push bx
    add bx, 1
    mov cx, 5
.w1:
    call lfn_put_utf16
    inc si
    add bx, 2
    loop .w1
    pop bx
    push bx
    add bx, 14
    mov cx, 6
.w2:
    call lfn_put_utf16
    inc si
    add bx, 2
    loop .w2
    pop bx
    push bx
    add bx, 28
    mov cx, 2
.w3:
    call lfn_put_utf16
    inc si
    add bx, 2
    loop .w3
    pop bx
    mov ax, di
    call mark_or_flush_root_idx
    pop di
    pop dx
    inc di
    dec dx
    jmp .wr_lfn_loop
.wr_lfn_err:
    pop di
    pop dx
    jmp .err_io

.wr_sfn:
    ; Write SFN entry at slot DI (0..disk_root_entries-1)
    xor ax, ax
    mov bx, di
    call dir_read_entry         ; ES:SI -> 32B slot
    jc .err_io
    mov bx, si
    push di
    push bx
    mov di, bx
    mov si, sfn_buf
    mov cx, 11
    rep movsb
    pop bx
    pop di
    mov al, [lfn_attr]
    test al, al
    jnz .attr_ok
    mov al, 0x20
.attr_ok:
    mov [es:bx + 11], al
    xor ax, ax
    mov [es:bx + 12], ax
    mov [es:bx + 14], ax
    mov [es:bx + 16], ax
    mov [es:bx + 18], ax
    mov [es:bx + 20], ax
    mov [es:bx + 22], ax
    mov [es:bx + 24], ax
    mov word [es:bx + 26], 0    ; first_cluster = 0
    mov word [es:bx + 28], 0    ; size_lo = 0
    mov word [es:bx + 30], 0    ; size_hi = 0
    mov ax, di
    call mark_or_flush_root_idx
    call flush_dirty_meta
    xor ax, ax                  ; first_cluster = 0
    xor dx, dx                  ; size_lo = 0
    call lfn_alloc_handle
    jc .err_too_many
    mov cx, 2                   ; action_taken = created
.ok:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    push ax
    xor ax, ax                  ; ZF=1
    pop ax
    clc                         ; CF=0
    ret
.err_not_found:
    mov ax, 0x0002
    jmp .err_out
.err_exists:
    mov ax, 0x0050
    jmp .err_out
.err_too_many:
    mov ax, 0x0004
    jmp .err_out
.err_io:
    mov ax, 0x0005
.err_out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop bx
    push ax
    xor ax, ax                  ; ZF=1
    pop ax
    stc                         ; CF=1
    ret

; lfn_alloc_handle: AX=first_cl, DX=size_lo, DI=dir_idx -> CF=0, AX=handle (5..8)
lfn_alloc_handle:
    push bx
    push cx
    push si
    mov bx, ftab
    mov cx, FTAB_SLOTS
    xor si, si
.ah_l:
    cmp byte [cs:bx], 0
    je .ah_got
    add bx, 12
    inc si
    loop .ah_l
    stc
    jmp .ah_ret
.ah_got:
    mov byte [cs:bx], 1
    mov [cs:bx + 2], ax
    mov [cs:bx + 4], ax
    mov [cs:bx + 6], dx
    mov word [cs:bx + 8], 0
    mov [cs:bx + 10], di
    mov ax, si
    add ax, 5
    clc
.ah_ret:
    pop si
    pop cx
    pop bx
    ret

; lfn_try_delete: DS:DX = ASCIIZ path -> CF=0 if deleted as LFN, CF=1 if not found
lfn_try_delete:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    mov si, dx
    call lfn_copy_input
    call lfn_is_long_name
    jnc .td_fail
    push cs
    pop ds
    call load_fat_and_root
    jc .td_fail
    call lfn_find_by_name
    jc .td_fail
    ; AX = sfn_idx, BX = first_lfn_idx
    mov si, ax                  ; SI = sfn_idx
    mov di, bx                  ; DI = first_lfn_idx
    ; Free FAT chain from SFN entry (0..disk_root_entries-1)
    push si
    xor ax, ax
    mov bx, si
    call dir_read_entry         ; ES:SI -> SFN entry
    mov ax, 0
    jc .td_no_cl
    mov ax, [es:si + 26]
.td_no_cl:
    pop si
    cmp ax, 2
    jb .td_mark
    call free_fat12_chain
.td_mark:
    ; Mark every entry from first_lfn_idx..sfn_idx as 0xE5
    mov dx, di
.td_loop:
    cmp dx, si
    ja .td_flush
    push si
    xor ax, ax
    mov bx, dx
    call dir_read_entry
    jc .td_mark_next
    mov byte [es:si], 0xE5
    mov ax, dx
    call mark_or_flush_root_idx
.td_mark_next:
    pop si
    inc dx
    jmp .td_loop
.td_flush:
    call flush_dirty_meta
    clc
    jmp .td_ret
.td_fail:
    stc
.td_ret:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; find_root_entry: matches sfn_buf against ROOT_SEG.
; Returns CF=0, AX=first_cluster, DX=size_lo (16-bit) or CF=1 if not found.
; bcd_to_bin: AL = packed BCD -> AL = binary (preserves other regs)
bcd_to_bin:
    push bx
    push cx
    mov ah, al
    and al, 0x0F
    mov cl, 4
    shr ah, cl
    mov bh, ah
    shl ah, 1
    shl ah, 1
    add ah, bh                  ; AH = tens * 5
    shl ah, 1                   ; AH = tens * 10
    add al, ah
    xor ah, ah
    pop cx
    pop bx
    ret

find_root_entry:
    push bx
    push cx
    push si
    push di
    push es

    xor bx, bx
.loop:
    xor ax, ax
    call dir_read_entry
    jc .not_found
    mov al, [es:si]
    test al, al
    jz .not_found
    cmp al, 0xE5
    je .next
    test byte [es:si + 11], 0x18
    jnz .next

    push bx
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop bx
    je .found
.next:
    inc bx
    jmp .loop
.not_found:
    stc
    jmp .ret
.found:
    xor ax, ax
    call dir_read_entry
    jc .not_found
    mov [cs:last_found_dir_idx], bx
    mov ax, [es:si + 26]
    mov dx, [es:si + 28]
    clc
.ret:
    pop es
    pop di
    pop si
    pop cx
    pop bx
    ret

; next_fat12_cluster: AX = cluster -> AX = next cluster (FAT16 raw 16-bit value, EOC=0xFFF8..0xFFFF)
next_fat12_cluster:
    push bx
    push cx
    push dx
    push es
    mov dx, FAT_SEG
    mov es, dx
    call is_cur_fat16
    je .fat16
    call is_fdd_fat_windowed
    je .fdd_win
    mov bx, ax
    shr bx, 1
    add bx, ax
    mov dx, [es:bx]
    test ax, 1
    jz .even
    mov cl, 4
    shr dx, cl
    jmp .out
.even:
    and dx, 0x0FFF
    jmp .out
.fdd_win:
    ; Byte offset = ax * 3 / 2; load 2-sector (1024B) window at FAT_SEG
    mov bx, ax
    shr bx, 1
    add bx, ax
    push bx                     ; save byte offset
    mov cl, 9
    shr bx, cl                  ; BX = starting 512B FAT sector index
    call load_fdd_fat_win
    pop bx
    jc .f16_err
    and bx, 0x01FF
    mov dx, [es:bx]
    test ax, 1
    jz .even
    mov cl, 4
    shr dx, cl
    jmp .out
.fat16:
    mov bx, ax
    mov cl, 8
    shr bx, cl                  ; FAT16 sector offset (256 entries per 512B sector)
    call load_hdd_fat_sec
    jc .f16_err
    mov bx, ax
    and bx, 0x00FF
    shl bx, 1
    mov dx, [es:bx]
    jmp .out
.f16_err:
    mov dx, 0xFFF8
.out:
    mov ax, dx
    pop es
    pop dx
    pop cx
    pop bx
    ret

do_type:
    mov word [tmp_cache_cl], 0
    mov si, [arg_ptr]
    push es
    push cs
    pop es
    mov di, sfn_raw_buf
    mov cx, 63
.dt_skip:
    lodsb
    cmp al, ' '
    je .dt_skip
    cmp al, 9
    je .dt_skip
    dec si
.dt_cp:
    lodsb
    test al, al
    jz .dt_cp_done
    cmp al, ' '
    je .dt_cp_done
    cmp al, 9
    je .dt_cp_done
    stosb
    loop .dt_cp
.dt_cp_done:
    mov byte [es:di], 0
    pop es
    call apply_path_drive
    jc .not_found
    call load_fat_and_root
    jc .disk_err
    call resolve_sfn_parent_dir
    jc .not_found
    call find_dir_sfn_entry
    jc .not_found

    ; AX = cluster, [last_found_size_lo/hi] = 32-bit size
    mov dx, [cs:last_found_size_lo]
    mov [file_rem], dx
    mov dx, [cs:last_found_size_hi]
    mov [type_rem_hi], dx
.cl_loop:
    cmp ax, 2
    jb .done
    call is_eoc_cluster
    jc .done
    mov dx, [file_rem]
    or dx, [type_rem_hi]
    jz .done
    push ax
    mov word [cs:tmp_cache_cl], 0
    call cl_to_lba_cx
    mov dx, TMP_SEG
    call fd_read_sectors
    pop ax
    jc .disk_err

    ; Output min(cluster_bytes, type_rem_hi:file_rem) bytes from TMP_SEG:0000
    push ax
    call get_cluster_bytes
    mov cx, ax                  ; CX = cluster_bytes
    pop ax
    cmp word [type_rem_hi], 0
    jne .cnt_ok
    cmp cx, [file_rem]
    jbe .cnt_ok
    mov cx, [file_rem]
.cnt_ok:
    sub [file_rem], cx
    sbb word [type_rem_hi], 0
    push ax
    push es
    mov ax, TMP_SEG
    mov es, ax
    xor si, si
.out_loop:
    mov al, [es:si]
    call con_putc
    inc si
    loop .out_loop
    pop es
    pop ax

    call next_fat12_cluster
    jmp .cl_loop

.done:
    call restore_path_drive
    ret
.not_found:
    call restore_path_drive
    mov dx, msg_not_found
    mov ah, 0x09
    int 0x21
    ret
.disk_err:
    call restore_path_drive
    mov dx, msg_disk_err
    mov ah, 0x09
    int 0x21
    ret

; do_path: PATH [dirs] or PATH=[dirs]
do_path:
    mov si, [arg_ptr]
.sk_sp:
    lodsb
    cmp al, ' '
    je .sk_sp
    cmp al, '='
    je .sk_sp
    dec si
    test al, al
    jnz .set_path
    ; No argument: print current PATH
    cmp byte [path_env], 0
    jne .show_path
    mov dx, msg_no_path
    mov ah, 0x09
    int 0x21
    ret
.show_path:
    mov dx, msg_path_eq
    mov ah, 0x09
    int 0x21
    mov si, path_env
.sh_lp:
    lodsb
    test al, al
    jz .sh_done
    call con_putc
    jmp .sh_lp
.sh_done:
    call print_crlf
    ret
.set_path:
    mov di, path_env
    mov cx, 127
.cp_lp:
    lodsb
    test al, al
    jz .cp_end
    mov [di], al
    inc di
    loop .cp_lp
.cp_end:
    mov byte [di], 0
    ret

; try_exec_with_path: tries tok_buf directly, then searches directories in path_env.
try_exec_with_path:
    call try_exec_com
    jnc .ok
    call try_exec_exe
    jnc .ok
    ; Skip PATH search if command already contains '\', '/', or ':'
    mov si, tok_buf
.chk_sep:
    lodsb
    test al, al
    jz .do_search
    cmp al, '\'
    je .fail
    cmp al, '/'
    je .fail
    cmp al, ':'
    je .fail
    jmp .chk_sep
.do_search:
    cmp byte [path_env], 0
    je .fail
    push es
    push cs
    pop es
    ; Save original command name into path_orig_tok
    mov si, tok_buf
    mov di, path_orig_tok
    mov cx, 15
.sv_lp:
    lodsb
    stosb
    test al, al
    jz .sv_done
    loop .sv_lp
    mov byte [di], 0
.sv_done:
    pop es
    mov si, path_env
.next_dir:
    ; Skip empty entries / spaces / semicolons
    lodsb
    test al, al
    jz .restore_fail
    cmp al, ';'
    je .next_dir
    cmp al, ' '
    je .next_dir
    dec si
    ; Copy dir entry into tok_buf (max 45 bytes)
    mov di, tok_buf
    mov cx, 45
    xor ah, ah                  ; last char written
.dir_cp:
    lodsb
    test al, al
    jz .dir_end
    cmp al, ';'
    je .dir_end
    cmp al, ' '
    je .dir_end
    test cx, cx
    jz .dir_cp
    mov [di], al
    mov ah, al
    inc di
    dec cx
    jmp .dir_cp
.dir_end:
    push ax                     ; save terminator AL and last char AH
    ; Append '\' if dir did not end with '\' or '/'
    cmp ah, '\'
    je .no_bs
    cmp ah, '/'
    je .no_bs
    mov byte [di], '\'
    inc di
.no_bs:
    ; Append original command name
    push si
    mov si, path_orig_tok
.cmd_cp:
    lodsb
    mov [di], al
    inc di
    test al, al
    jnz .cmd_cp
    pop si
    push si
    call try_exec_com
    jnc .found
    call try_exec_exe
    jnc .found
    pop si
    pop ax
    test al, al
    jz .restore_fail
    jmp .next_dir
.found:
    pop si
    pop ax
.ok:
    clc
    ret
.restore_fail:
    push es
    push cs
    pop es
    mov si, path_orig_tok
    mov di, tok_buf
.rs_lp:
    lodsb
    stosb
    test al, al
    jnz .rs_lp
    pop es
.fail:
    stc
    ret

; try_exec_com: tries to run tok_buf (+ ".COM" default) with optional drive/dir prefix.
; Returns CF=1 if not found (caller prints Bad command).
try_exec_com:
    push es
    push cs
    pop es
    mov si, tok_buf
    mov di, sfn_raw_buf
    mov cx, 63
    rep movsb
    pop es
    call apply_path_drive
    jc .not_found_nr
    call load_fat_and_root
    jc .not_found
    mov di, ext_com
    call resolve_sfn_parent_dir_ext
    jc .not_found
    call find_dir_sfn_entry
    jc .not_found
    call save_exec_argv0

    ; Load cluster chain into cur_base_psp+0x10 with upper-bound check
    push ax
    mov ax, [cur_base_psp]
    add ax, 0x10
    mov [exec_seg], ax
    pop ax
.load_loop:
    cmp ax, 2
    jb .loaded
    call is_eoc_cluster
    jc .loaded
    push ax
    call get_cluster_paras
    add ax, [exec_seg]
    cmp ax, [mcb_limit_seg]
    pop ax
    ja .not_found
    push ax
    call cl_to_lba_cx
    mov dx, [exec_seg]
    call fd_read_sectors
    pop ax
    jc .not_found
    call advance_exec_seg
    call next_fat12_cluster
    jmp .load_loop

.loaded:
    call restore_path_drive
    ; MS-DOS compatibility: auto-dispatch MZ/ZM header inside a .COM file
    push es
    mov ax, [cur_base_psp]
    add ax, 0x10
    mov es, ax
    mov ax, [es:0x00]
    pop es
    cmp ax, 0x5A4D
    je try_exec_exe.loaded
    cmp ax, 0x4D5A
    je try_exec_exe.loaded

    ; Reset process state (DTA, ftab, MCB watermark) and build PSP + cmdline tail
    call reset_proc_state
    mov ax, [cur_base_psp]
    add ax, 0x1001              ; leave 1 paragraph for child MCB below child_psp
    cmp ax, [mcb_limit_seg]
    jbe .com_mcb_ok
    mov ax, [mcb_limit_seg]
.com_mcb_ok:
    mov [mcb_next_seg], ax
    call mcb_sync_psp_and_tail
    push es
    mov ax, [cur_base_psp]
    mov bx, ax
    dec ax
    mov es, ax
    mov byte [es:0x00], 'Z'     ; last block
    mov [es:0x01], bx           ; owner = PSP
    mov ax, [mcb_limit_seg]
    sub ax, bx
    mov [es:0x03], ax           ; size in paragraphs

    ; Build minimal 256-byte PSP at cur_base_psp:0000
    mov es, bx
    xor di, di
    mov cx, 128
    xor ax, ax
    rep stosw
    mov word [es:0x00], 0x20CD  ; INT 20h
    mov ax, [mcb_limit_seg]
    mov [es:0x02], ax           ; top of free conventional memory
    mov [es:0x16], bx           ; parent PSP (self, never 0000h)
    mov [cur_psp], bx
    call build_psp_env
    call copy_psp_cmdline
    pop es

    ; Transfer control to .COM at cur_base_psp:0100 with CS=DS=ES=SS=cur_base_psp, SP=FFFEh
    cli
    mov ax, [cur_base_psp]
    mov ds, ax
    mov es, ax
    mov ss, ax
    mov sp, 0xFFFE
    xor bx, bx
    push bx                     ; RET hits PSP:0000 (INT 20h)
    push ax
    mov bx, 0x0100
    push bx
    sti
    retf

.not_found:
    call restore_path_drive
.not_found_nr:
    stc
    ret

; reset_proc_state: clears open handle table (ftab) and resets DTA to PSP_SEG:0080h.
reset_proc_state:
    mov word [cs:redir_hdl_1], 0xFFFF
    mov word [cs:redir_hdl_2], 0xFFFF
    push ax
    push cx
    push di
    push es
    push cs
    pop es
    mov di, ftab
    mov cx, FTAB_BYTES
    xor al, al
    rep stosb
    mov di, ftab_dir_cl
    mov cx, FTAB_SLOTS * 3      ; ftab_dir_cl + ftab_size_hi + ftab_pos_hi
    xor ax, ax
    rep stosw
    mov di, mcb_alloc_tab
    mov cx, 16 * 5
    xor al, al
    rep stosb
    mov word [tmp_cache_cl], 0
    mov ax, [cur_base_psp]
    mov [dta_seg], ax
    mov word [dta_off], 0x0080
    pop es
    pop di
    pop cx
    pop ax
    ret

; save_exec_argv0: builds CS:exec_argv0_buf = "<DRV>:\<dir>\<NAME>.<EXT>\0"
; Uses current [cur_drive], [has_dir_part], [tmp_dir_path], [cwd_paths], and [sfn_buf].
save_exec_argv0:
    push ax
    push bx
    push cx
    push si
    push di
    push es
    push cs
    pop es
    mov di, exec_argv0_buf
    mov al, [cur_drive]
    add al, 'A'
    stosb
    mov al, ':'
    stosb
    mov al, '\'
    stosb
    cmp byte [has_dir_part], 0
    jne .use_tmp_dir
    call get_cwd_path_si
    jmp .cp_dir
.use_tmp_dir:
    mov si, tmp_dir_path
.cp_dir:
    xor bl, bl                  ; track last non-zero char written
.dir_lp:
    lodsb
    test al, al
    jz .dir_done
    stosb
    mov bl, al
    jmp .dir_lp
.dir_done:
    test bl, bl
    jz .no_sep
    cmp bl, '\'
    je .no_sep
    mov al, '\'
    stosb
.no_sep:
    ; Copy 8-char name trimmed of trailing spaces
    mov si, sfn_buf
    mov cx, 8
.nm_lp:
    lodsb
    cmp al, ' '
    je .nm_skip
    stosb
.nm_skip:
    loop .nm_lp
    ; Check if extension (sfn_buf+8..10) has any non-space char
    mov si, sfn_buf + 8
    cmp byte [si], ' '
    jne .has_ext
    cmp byte [si + 1], ' '
    jne .has_ext
    cmp byte [si + 2], ' '
    je .end_str
.has_ext:
    mov al, '.'
    stosb
    mov cx, 3
.ex_lp:
    lodsb
    cmp al, ' '
    je .ex_skip
    stosb
.ex_skip:
    loop .ex_lp
.end_str:
    xor al, al
    stosb
    pop es
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    ret

; build_psp_env: ES = target PSP seg; writes ENV_SEG:0000 and sets [es:0x002C] = ENV_SEG
; Format: [PATH=<path_env>\0]\0 + 01 00 + <exec_argv0_buf>\0
build_psp_env:
    push ax
    push cx
    push si
    push di
    push es
    mov word [es:0x002C], ENV_SEG
    mov ax, ENV_SEG
    mov es, ax
    xor di, di
    cmp byte [path_env], 0
    je .no_path
    ; Write "PATH="
    mov byte [es:di], 'P'
    mov byte [es:di + 1], 'A'
    mov byte [es:di + 2], 'T'
    mov byte [es:di + 3], 'H'
    mov byte [es:di + 4], '='
    add di, 5
    mov si, path_env
    mov cx, 127
.cp_path:
    lodsb
    test al, al
    jz .path_end
    stosb
    loop .cp_path
.path_end:
    xor al, al
    stosb                       ; terminate PATH=...
    stosb                       ; end of env block
    jmp .argv0
.no_path:
    xor ax, ax
    stosw                       ; empty env block: 00 00
.argv0:
    mov ax, 0x0001
    stosw                       ; WORD count = 1 (DOS 3.0+ argv[0] marker)
    mov si, exec_argv0_buf
    mov cx, 79
.cp_a0:
    lodsb
    stosb
    test al, al
    jz .done
    loop .cp_a0
    xor al, al
    stosb
.done:
    pop es
    pop di
    pop si
    pop cx
    pop ax
    ret

exec_argv0_buf: times 80 db 0

; copy_psp_cmdline: ES=PSP_SEG; writes [arg_ptr] into PSP:[0x80..0xFF]
; Format: [len][optional ' ' + up to 125 bytes][0x0D]
copy_psp_cmdline:
    push ax
    push cx
    push si
    push di
    mov si, [arg_ptr]
    mov di, 0x0081
    xor cx, cx
    cmp byte [si], 0
    je .done
    mov byte [es:di], ' '
    inc di
    inc cx
.loop:
    lodsb
    test al, al
    jz .done
    cmp cx, 126
    jae .done
    mov [es:di], al
    inc di
    inc cx
    jmp .loop
.done:
    mov byte [es:di], 0x0D
    mov [es:0x0080], cl
    pop di
    pop si
    pop cx
    pop ax
    ret

; try_exec_exe: loads and runs an MZ .EXE (default ext "EXE") with optional drive/dir prefix.
; Zero-copy load at PSP_SEG+0x10; image_seg = PSP_SEG+0x10 + e_cparhdr.
try_exec_exe:
    push es
    push cs
    pop es
    mov si, tok_buf
    mov di, sfn_raw_buf
    mov cx, 63
    rep movsb
    pop es
    call apply_path_drive
    jc .not_found_nr
    call load_fat_and_root
    jc .not_found
    mov di, ext_exe
    call resolve_sfn_parent_dir_ext
    jc .not_found
    call find_dir_sfn_entry
    jc .not_found
    call save_exec_argv0

    ; Load MZ .EXE cluster chain into PSP_SEG+0x10, stopping at e_cp/e_cblp boundary
    ; so overlayed EXEs larger than conventional RAM (e.g. TC.EXE) load cleanly.
    mov word [exec_seg], PSP_SEG + 0x10
    mov word [mz_load_end], 0xFFFF
.load_loop:
    cmp ax, 2
    jb .loaded
    call is_eoc_cluster
    jc .loaded
    mov bx, [exec_seg]
    cmp bx, [mz_load_end]
    jae .loaded
    push ax
    call get_cluster_paras
    add ax, [exec_seg]
    cmp ax, [mcb_limit_seg]
    pop ax
    ja .not_found
    push ax
    call cl_to_lba_cx
    mov dx, [exec_seg]
    call fd_read_sectors
    pop ax
    jc .not_found
    cmp word [exec_seg], PSP_SEG + 0x10
    jne .not_first_cl
    push es
    push ax
    mov ax, PSP_SEG + 0x10
    mov es, ax
    call calc_mz_load_end
    jc .no_mz_lim
    mov [mz_load_end], ax
.no_mz_lim:
    pop ax
    pop es
.not_first_cl:
    call advance_exec_seg
    call next_fat12_cluster
    jmp .load_loop

.loaded:
    call restore_path_drive
    push es
    mov ax, PSP_SEG + 0x10
    mov es, ax

    ; Verify MZ / ZM signature
    mov ax, [es:0x00]
    cmp ax, 0x5A4D
    je .mz_ok
    cmp ax, 0x4D5A
    je .mz_ok
    pop es
    stc
    ret
.mz_ok:
    ; Validate loaded paragraph count against MZ header (Issue #63)
    mov ax, [exec_seg]
    mov dx, es
    sub ax, dx
    call validate_mz_image
    jnc .mz_valid
    pop es
    stc
    ret
.mz_valid:
    ; Read header fields (ES = PSP_SEG + 0x10 = final image_seg)
    mov cx, [es:0x06]           ; e_crlc (reloc count)
    mov bx, [es:0x08]           ; e_cparhdr (header paragraphs)
    push bx                     ; save e_cparhdr for header-strip shift
    push word [es:0x04]         ; save e_cp for header-strip shift
    mov ax, [es:0x0E]           ; e_ss
    mov [exe_ss], ax
    mov ax, [es:0x10]           ; e_sp
    mov [exe_sp], ax
    mov ax, [es:0x14]           ; e_ip
    mov [exe_ip], ax
    mov ax, [es:0x16]           ; e_cs
    mov [exe_cs], ax
    mov si, [es:0x18]           ; e_lfarlc (reloc table offset)

    ; final image_seg = PSP_SEG + 0x10; raw_image_seg = image_seg + e_cparhdr
    mov ax, PSP_SEG + 0x10
    mov [exe_img_seg], ax
    add [exe_ss], ax
    add [exe_cs], ax
    mov dx, ax
    add dx, bx                  ; DX = raw_image_seg

    ; Apply relocation fixups: word [(raw_image_seg + rel_seg):rel_off] += final image_seg
    push ds
    test cx, cx
    jz .reloc_done
.reloc_loop:
    mov di, [es:si]             ; rel_off
    mov ax, [es:si + 2]         ; rel_seg
    add si, 4
    add ax, dx                  ; target segment = raw_image_seg + rel_seg
    mov ds, ax
    mov ax, [cs:exe_img_seg]
    add [di], ax
    loop .reloc_loop
.reloc_done:
    pop ds

    ; Compute bump allocator limit BEFORE stripping header (reads e_minalloc at ES:0x0A)
    call calc_mz_mcb_next
    mov [mcb_next_seg], ax

    ; Strip MZ header so load_module:0000 sits at PSP_SEG+0x10:0000 (PSP_SEG:0100)
    pop ax                      ; AX = e_cp
    pop cx                      ; CX = e_cparhdr
    mov bx, PSP_SEG + 0x10
    call strip_mz_header

    ; Reset process state and write DOS sentinel 'M' MCB (PSP_SEG-2) + PSP 'Z' MCB (PSP_SEG-1)
    call reset_proc_state
    mov ax, PSP_SEG - 2
    mov bl, 0x4D                ; 'M'
    mov cx, 0x0008              ; owner = DOS system
    xor dx, dx                  ; size = 0 -> next MCB is PSP_SEG - 1
    call mcb_write_hdr
    mov ax, PSP_SEG - 1
    mov bl, 0x5A                ; 'Z'
    mov cx, PSP_SEG
    mov dx, [mcb_limit_seg]
    sub dx, PSP_SEG
    call mcb_write_hdr

    ; Build minimal 256-byte PSP at PSP_SEG:0000
    mov ax, PSP_SEG
    mov es, ax
    xor di, di
    mov cx, 128
    xor ax, ax
    rep stosw
    mov word [es:0x00], 0x20CD  ; INT 20h
    mov ax, [mcb_limit_seg]
    mov [es:0x02], ax
    mov word [es:0x16], PSP_SEG
    mov word [cur_psp], PSP_SEG
    call build_psp_env
    call copy_psp_cmdline
    pop es
    ; Keep PSP_SEG MCB as a single 'Z' block spanning PSP_SEG..mcb_limit_seg
    ; (standard MS-DOS contract: EXE owns all free conventional RAM until it calls AH=4Ah).

    ; Jump to (exe_cs:exe_ip) with DS=ES=PSP_SEG, SS:SP=(exe_ss:exe_sp)
    cli
    mov bx, [exe_cs]
    mov cx, [exe_ip]
    mov dx, [exe_ss]
    mov bp, [exe_sp]
    mov ax, PSP_SEG
    mov ds, ax
    mov es, ax
    mov ss, dx
    mov sp, bp
    push bx
    push cx
    sti
    retf

.not_found:
    call restore_path_drive
.not_found_nr:
    stc
    ret

; fd_write_sectors: AX=LBA, CX=count, DX=src_seg
;   FDD 3-mode: dynamic fdd_spt / fdd_heads / fdd_n / fdd_bps_shift / fdd_para_shift
;   HDD IDE: LBA form (AL=00h, AH=05h), part_lba+AX, 512B/sector (SPEC-0030)
fd_write_sectors:
    mov word [tmp_cache_cl], 0
    push bx
    push dx
    push si
    push di
    push bp
    push es

    mov di, ax
    mov si, cx
    mov es, dx
    call is_cur_hdd
    je .hdd_loop
.loop:
    test si, si
    jz .ok
    mov ax, di
    xor dx, dx
    mov bx, [cs:fdd_spt]
    div bx                      ; AX=track, DX=sec0 (0..spt-1)
    mov bl, dl
    inc bl                      ; BL = sector (1-based)
    ; chunk = min(SI, spt - sec0) sectors within the current track
    mov cx, [cs:fdd_spt]
    sub cx, dx
    cmp cx, si
    jbe .w_chunk_ok
    mov cx, si
.w_chunk_ok:
    push cx                     ; save chunk sector count
    xor dx, dx
    mov bp, [cs:fdd_heads]
    div bp                      ; AX=cyl, DX=head
    mov cl, al                  ; CL=cyl
    mov dh, dl                  ; DH=head
    mov dl, bl                  ; DL=sector
    pop bx                      ; BX=chunk
    push bx
    mov cl, al                  ; keep CL=cyl (save/restore around shift)
    push cx
    mov cl, [cs:fdd_bps_shift]
    shl bx, cl                  ; BX = chunk * bps
    pop cx
    mov ch, [cs:fdd_n]          ; N=3 (1024B) or N=2 (512B)
    call get_int1b_dev
    mov ah, 0x55                ; PC-98 INT 1Bh: MFM + Seek + WRITE
    xor bp, bp
    int 0x1B
    pop cx                      ; CX = chunk
    jc .err

    add di, cx
    sub si, cx
    push cx
    mov ax, cx
    mov cl, [cs:fdd_para_shift] ; 6 (1024B) or 5 (512B)
    shl ax, cl
    mov bx, es
    add bx, ax
    mov es, bx
    pop cx
    jmp .loop
.hdd_loop:
    test si, si
    jz .ok
    ; Batch up to 64 sectors (32 KB) per IDE INT 1Bh call
    mov cx, si
    cmp cx, 64
    jbe .wh_chunk_ok
    mov cx, 64
.wh_chunk_ok:
    push cx                     ; save chunk
    mov bx, cx
    push cx
    mov cl, 9
    shl bx, cl                  ; BX = chunk * 512 bytes
    pop cx
    mov cx, di
    add cx, [cs:disk_part_lo]
    mov dx, [cs:disk_part_hi]
    adc dx, 0
    mov ah, 0x05                ; AH=05h WRITE
    mov al, [cs:hdd_unit]       ; AL=unit (0=HDD1, 1=HDD2)
    xor bp, bp
    int 0x1B
    pop cx                      ; CX = chunk
    jc .err
    add di, cx
    sub si, cx
    mov ax, cx
    mov cl, 5                   ; * 32 paragraphs (512B/sec)
    shl ax, cl
    mov bx, es
    add bx, ax
    mov es, bx
    jmp .hdd_loop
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

; get_int1b_dev: returns PC-98 INT 1Bh DA/UA in AL for active FDD (3-mode aware)
get_int1b_dev:
    mov al, [cs:fdd_daua]
    ret

; fdd_phys_unit: returns DL = 0 or 1 for cur_drive (when FDD)
fdd_phys_unit:
    cmp byte [cs:cur_drive], 1
    jne .u0
    cmp byte [cs:disk_is_hdd], 1
    jne .u1
    cmp byte [cs:hdd_drv_num], 0
    je .u0
.u1:
    mov dl, 1
    ret
.u0:
    xor dl, dl
    ret

; is_fdd_fat_windowed: ZF=1 if active drive is FDD with >2KB FAT (>4 x 512B or >2 x 1024B)
is_fdd_fat_windowed:
    call is_cur_hdd
    je .no
    cmp word [cs:fdd_bps], 1024
    je .chk1024
    cmp word [cs:fdd_fat_secs], 4
    ja .yes
    jmp .no
.chk1024:
    cmp word [cs:fdd_fat_secs], 2
    ja .yes
.no:
    cmp sp, 0                   ; ZF=0 (SP is non-zero), preserves all regs
    ret
.yes:
    cmp al, al                  ; ZF=1, preserves all regs
    ret

; fdd_probe_cur: probes active FDD (1.2MB 2HD -> 1.44MB 3-mode -> 640K/720K 2DD)
; Reads boot sector into TMP_SEG:0000 and populates fdd_*. CF=1 on failure.
fdd_probe_cur:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    call fdd_phys_unit          ; DL = 0 or 1
    mov dh, dl                  ; save physical unit in DH
    ; Try 1: 1.2MB 2HD (class 0x90, N=3, 1024B)
    mov al, 0x90
    or al, dh
    mov bx, 1024
    mov cx, 0x0300
    call .try_boot
    jnc .parse
    ; Try 2: 1.44MB 3-mode (class 0x30, N=2, 512B)
    mov al, 0x30
    or al, dh
    mov bx, 512
    mov cx, 0x0200
    call .try_boot
    jnc .parse
    ; Try 3: 640KB/720KB 2DD (class 0x70, N=2, 512B)
    mov al, 0x70
    or al, dh
    mov bx, 512
    mov cx, 0x0200
    call .try_boot
    jc .fail
.parse:
    ; AL = working DA/UA, CH = working N, BX = probed bps
    mov [cs:fdd_daua], al
    mov [cs:fdd_n], ch
    mov ax, TMP_SEG
    mov es, ax
    mov ax, [es:0x0B]           ; BPB bytes_per_sector
    cmp ax, 512
    je .bps_ok
    cmp ax, 1024
    je .bps_ok
    jmp .fail
.bps_ok:
    mov [cs:fdd_bps], ax
    cmp ax, 1024
    je .shifts_1024
    mov byte [cs:fdd_bps_shift], 9
    mov byte [cs:fdd_para_shift], 5
    mov byte [cs:fdd_ent_shift], 4
    mov byte [cs:fdd_n], 2
    jmp .shifts_done
.shifts_1024:
    mov byte [cs:fdd_bps_shift], 10
    mov byte [cs:fdd_para_shift], 6
    mov byte [cs:fdd_ent_shift], 5
    mov byte [cs:fdd_n], 3
.shifts_done:
    mov al, [es:0x0D]           ; BPB sectors_per_cluster
    test al, al
    jz .fail
    mov [cs:fdd_spc], al
    mov ax, [es:0x0E]           ; BPB reserved_sectors
    test ax, ax
    jz .fail
    mov [cs:fdd_fat_lba], ax
    mov bx, [es:0x16]           ; BPB sectors_per_fat
    test bx, bx
    jz .fail
    mov [cs:fdd_fat_secs], bx
    add ax, bx
    mov [cs:fdd_fat2_lba], ax
    xor ch, ch
    mov cl, [es:0x10]           ; BPB num_fats
    test cl, cl
    jz .fail
    mov ax, bx
    mul cx
    add ax, [cs:fdd_fat_lba]
    mov [cs:fdd_root_lba], ax
    mov bx, [es:0x11]           ; BPB root_entries
    test bx, bx
    jz .fail
    mov [cs:fdd_root_entries], bx
    mov ax, bx
    mov cl, 5
    shl ax, cl                  ; root_entries * 32
    mov bx, [cs:fdd_bps]
    add ax, bx
    dec ax
    mov cl, [cs:fdd_bps_shift]
    shr ax, cl
    mov [cs:fdd_root_secs], ax
    add ax, [cs:fdd_root_lba]
    mov [cs:fdd_data_lba], ax
    mov ax, [es:0x18]           ; BPB sectors_per_track
    test ax, ax
    jz .fail
    mov [cs:fdd_spt], ax
    mov ax, [es:0x1A]           ; BPB heads
    cmp ax, 1
    je .hd_ok
    cmp ax, 2
    je .hd_ok
    mov ax, 2
.hd_ok:
    mov [cs:fdd_heads], ax
    mov al, [es:0x15]           ; BPB media descriptor
    mov [cs:fdd_media], al
    mov ax, [es:0x13]           ; BPB total_sectors16
    test ax, ax
    jz .def_max
    sub ax, [cs:fdd_data_lba]
    jc .def_max
    xor dx, dx
    xor ch, ch
    mov cl, [cs:fdd_spc]
    div cx
    add ax, 2
    mov [cs:fdd_max_cl], ax
    jmp .ok
.def_max:
    mov word [cs:fdd_max_cl], 1223
.ok:
    clc
    jmp .ret
.try_boot:
    push ax
    push cx
    push dx
    mov ah, 0x56                ; MFM + Seek + READ
    mov dx, 0x0001              ; H=0, R=1
    mov bp, TMP_SEG
    mov es, bp
    xor bp, bp
    int 0x1B
    pop dx
    pop cx
    pop ax
    ret
.fail:
    stc
.ret:
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; flush_fdd_fat_sec: writes dirty 2-sector (1024B) FDD FAT12 window back to FAT1 & FAT2
flush_fdd_fat_sec:
    cmp byte [cs:fdd_fat_dirty], 0
    je .done
    cmp word [cs:fdd_fat_cached], 0xFFFF
    je .done
    push ax
    push bx
    push cx
    push dx
    mov bx, [cs:fdd_fat_cached]
    mov cx, 2
    mov ax, [cs:fdd_fat_secs]
    sub ax, bx
    cmp ax, 2
    jae .cnt_ok
    mov cx, ax
.cnt_ok:
    mov ax, [cs:fdd_fat_lba]
    add ax, bx
    mov dx, FAT_SEG
    call fd_write_sectors
    mov ax, [cs:fdd_fat2_lba]
    add ax, bx
    mov dx, FAT_SEG
    call fd_write_sectors
    mov byte [cs:fdd_fat_dirty], 0
    pop dx
    pop cx
    pop bx
    pop ax
.done:
    clc
    ret

; load_fdd_fat_win: BX = starting 512B FAT sector index -> loads up to 2 sectors into FAT_SEG
load_fdd_fat_win:
    cmp bx, [cs:fdd_fat_cached]
    je .hit
    call flush_fdd_fat_sec
    push ax
    push bx
    push cx
    push dx
    mov cx, 2
    mov ax, [cs:fdd_fat_secs]
    sub ax, bx
    cmp ax, 2
    jae .cnt_ok
    mov cx, ax
.cnt_ok:
    mov ax, [cs:fdd_fat_lba]
    add ax, bx
    mov dx, FAT_SEG
    call fd_read_sectors
    pop dx
    pop cx
    pop bx
    pop ax
    jc .err
    mov [cs:fdd_fat_cached], bx
.hit:
    clc
.err:
    ret

; mark_root_dirty_idx: AX = root dir entry index (0..191)
mark_root_dirty_idx:
    push ax
    push cx
    push dx
    call is_cur_hdd
    je .hdd
    mov cl, [cs:fdd_ent_shift]  ; 5 (1024B) or 4 (512B)
    jmp .shift
.hdd:
    mov cl, 4                   ; 16 entries per 512B sector
.shift:
    shr ax, cl
    cmp ax, 16
    jae .done
    mov cl, al
    mov dx, 1
    shl dx, cl
    or [cs:root_dirty_mask], dx
.done:
    pop dx
    pop cx
    pop ax
    ret

; flush_dirty_meta: write ONLY dirty sectors in fat_dirty_mask & root_dirty_mask
; Returns CF=1 if any sector write failed, CF=0 otherwise.
flush_dirty_meta:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    mov byte [cs:flush_err], 0
    ; Flush dirty FAT sectors (FAT1 + FAT2)
    call is_cur_fat16
    jne .fat_chk_fdd_win
    call flush_hdd_fat_sec
    jnc .root_start
    mov byte [cs:flush_err], 1
    jmp .root_start
.fat_chk_fdd_win:
    call is_fdd_fat_windowed
    jne .fat_loop_init
    call flush_fdd_fat_sec
    jnc .root_start
    mov byte [cs:flush_err], 1
    jmp .root_start
.fat_loop_init:
    xor si, si                  ; sector index 0..7
.fat_loop:
    cmp si, 8
    jae .root_start
    mov cx, si
    mov ax, 1
    shl ax, cl
    test [cs:fat_dirty_mask], al
    jz .fat_next
    ; FAT1 sector si
    call is_cur_hdd
    je .fat_hdd
    mov ax, [cs:fdd_fat_lba]
    add ax, si
    push ax
    mov ax, si
    mov cl, [cs:fdd_para_shift] ; 6 (1024B) or 5 (512B)
    shl ax, cl
    add ax, FAT_SEG
    mov dx, ax
    pop ax
    mov cx, 1
    call fd_write_sectors
    jnc .fat_fd2
    mov byte [cs:flush_err], 1
.fat_fd2:
    ; FAT2 sector si
    mov ax, [cs:fdd_fat2_lba]
    add ax, si
    mov cx, 1
    call fd_write_sectors
    jnc .fat_next
    mov byte [cs:flush_err], 1
    jmp .fat_next
.fat_hdd:
    mov ax, [cs:disk_fat_lba]
    add ax, si
    push ax
    mov ax, si
    mov cl, 5                   ; * 32 paragraphs (512B)
    shl ax, cl
    add ax, FAT_SEG
    mov dx, ax
    pop ax
    mov cx, 1
    call fd_write_sectors
    jnc .fat_hdd2
    mov byte [cs:flush_err], 1
.fat_hdd2:
    mov ax, [cs:disk_fat2_lba]
    add ax, si
    mov cx, 1
    call fd_write_sectors
    jnc .fat_next
    mov byte [cs:flush_err], 1
.fat_next:
    inc si
    jmp .fat_loop

.root_start:
    mov byte [cs:fat_dirty_mask], 0
    xor si, si                  ; sector index 0..15
.root_loop:
    cmp si, 16
    jae .all_done
    mov cx, si
    mov ax, 1
    shl ax, cl
    test [cs:root_dirty_mask], ax
    jz .root_next
    call is_cur_hdd
    je .root_hdd
    mov ax, [cs:fdd_root_lba]
    add ax, si
    push ax
    mov ax, si
    mov cl, [cs:fdd_para_shift] ; 6 (1024B) or 5 (512B)
    shl ax, cl
    add ax, ROOT_SEG
    mov dx, ax
    pop ax
    mov cx, 1
    call fd_write_sectors
    jnc .root_next
    mov byte [cs:flush_err], 1
    jmp .root_next
.root_hdd:
    mov ax, [cs:disk_root_lba]
    add ax, si
    push ax
    mov ax, si
    mov cl, 5                   ; * 32 paragraphs (512B)
    shl ax, cl
    add ax, ROOT_SEG
    mov dx, ax
    pop ax
    mov cx, 1
    call fd_write_sectors
    jnc .root_next
    mov byte [cs:flush_err], 1
.root_next:
    inc si
    jmp .root_loop

.all_done:
    mov word [cs:root_dirty_mask], 0
    cmp byte [cs:flush_err], 0
    je .all_ok
    stc
    jmp .all_ret
.all_ok:
    clc
.all_ret:
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

sync_fat_and_root:
    ; Mark all root sectors dirty, keep FAT selective if fat_dirty_mask != 0
    mov word [cs:root_dirty_mask], 0x003F
    call is_cur_hdd
    je .all12
    cmp word [cs:fdd_bps], 512
    jne .go
.all12:
    mov word [cs:root_dirty_mask], 0x0FFF
.go:
    call flush_dirty_meta
    clc
    ret

; flush_hdd_fat_sec: writes cached 512B FAT16 sector in FAT_SEG to FAT1 & FAT2 if dirty
flush_hdd_fat_sec:
    cmp byte [cs:hdd_fat_sec_dirty], 0
    je .done
    cmp word [cs:hdd_fat_cached_sec], 0xFFFF
    je .done
    push ax
    push cx
    push dx
    mov ax, [cs:disk_fat_lba]
    add ax, [cs:hdd_fat_cached_sec]
    mov cx, 1
    mov dx, FAT_SEG
    call fd_write_sectors
    mov ax, [cs:disk_fat2_lba]
    add ax, [cs:hdd_fat_cached_sec]
    mov cx, 1
    mov dx, FAT_SEG
    call fd_write_sectors
    mov byte [cs:hdd_fat_sec_dirty], 0
    pop dx
    pop cx
    pop ax
.done:
    clc
    ret

; load_hdd_fat_sec: BX = FAT16 sector index -> loads 512B sector into FAT_SEG:0000
load_hdd_fat_sec:
    cmp bx, [cs:hdd_fat_cached_sec]
    je .hit
    call flush_hdd_fat_sec
    push ax
    push cx
    push dx
    mov ax, [cs:disk_fat_lba]
    add ax, bx
    mov cx, 1
    mov dx, FAT_SEG
    call fd_read_sectors
    pop dx
    pop cx
    pop ax
    jc .err
    mov [cs:hdd_fat_cached_sec], bx
.hit:
    clc
.err:
    ret

; set_fat12_cluster: AX=cluster, DX=value (handles FAT16 when disk_is_fat16=1)
set_fat12_cluster:
    push bx
    push cx
    push dx
    push es
    mov bx, FAT_SEG
    mov es, bx
    call is_cur_fat16
    je .fat16
    call is_fdd_fat_windowed
    je .fdd_win
    mov bx, ax
    shr bx, 1
    add bx, ax
    test ax, 1
    jz .even
    mov cl, 4
    shl dx, cl
    and word [es:bx], 0x000F
    or [es:bx], dx
    jmp .mark_f12
.even:
    and dx, 0x0FFF
    and word [es:bx], 0xF000
    or [es:bx], dx
.mark_f12:
    ; Mark FAT sector(s) containing byte offset BX (and BX+1) dirty
    push ax
    mov ax, bx
    mov cl, [cs:fdd_bps_shift]  ; 10 (1024B) or 9 (512B)
    shr ax, cl
    mov cl, al
    mov al, 1
    shl al, cl
    or [cs:fat_dirty_mask], al
    mov ax, bx
    inc ax
    mov cl, [cs:fdd_bps_shift]
    shr ax, cl
    mov cl, al
    mov al, 1
    shl al, cl
    or [cs:fat_dirty_mask], al
    pop ax
    jmp .done
.fdd_win:
    mov bx, ax
    shr bx, 1
    add bx, ax
    push bx
    mov cl, 9
    shr bx, cl
    call load_fdd_fat_win
    pop bx
    jc .done
    and bx, 0x01FF
    test ax, 1
    jz .fw_even
    mov cl, 4
    shl dx, cl
    and word [es:bx], 0x000F
    or [es:bx], dx
    jmp .fw_dirty
.fw_even:
    and dx, 0x0FFF
    and word [es:bx], 0xF000
    or [es:bx], dx
.fw_dirty:
    mov byte [cs:fdd_fat_dirty], 1
    jmp .done
.fat16:
    cmp dx, 0xFFF8
    jb .f16_store
    mov dx, 0xFFFF
.f16_store:
    mov bx, ax
    mov cl, 8
    shr bx, cl
    call load_hdd_fat_sec
    jc .done
    mov bx, ax
    and bx, 0x00FF
    shl bx, 1
    mov [es:bx], dx
    mov byte [cs:hdd_fat_sec_dirty], 1
.done:
    pop es
    pop dx
    pop cx
    pop bx
    ret

; alloc_free_cluster: scans FAT1 for free cluster -> CF=0, AX=cluster (marked EOC)
; Uses alloc_hint_cl (reset on FAT reload) for O(1) sequential allocation with wrap-around.
alloc_free_cluster:
    push bx
    push cx
    push dx
    push si
    call is_cur_hdd
    je .max_hdd
    mov bx, [cs:fdd_max_cl]
    jmp .max_ok
.max_hdd:
    mov bx, [cs:disk_max_cl]
.max_ok:
    mov cx, [cs:alloc_hint_cl]
    cmp cx, 2
    jb .hint_reset
    cmp cx, bx
    jb .hint_ok
.hint_reset:
    mov cx, 2
.hint_ok:
    mov si, cx                  ; SI = starting cluster (for wrap-around stop)
    xor dx, dx                  ; DL = 0 (first pass), 1 (wrapped pass)
.loop:
    cmp cx, bx
    jb .chk_wrap_end
    test dl, dl
    jnz .full
    mov dl, 1
    mov cx, 2
.chk_wrap_end:
    test dl, dl
    jz .probe
    cmp cx, si
    jae .full
.probe:
    mov ax, cx
    call next_fat12_cluster
    test ax, ax
    jnz .next
    mov ax, cx
    push dx
    mov dx, 0x0FFF
    call is_cur_fat16
    jne .mark_eoc
    mov dx, 0xFFFF
.mark_eoc:
    call set_fat12_cluster
    pop dx
    mov ax, cx
    inc ax
    cmp ax, bx
    jb .save_hint
    mov ax, 2
.save_hint:
    mov [cs:alloc_hint_cl], ax
    mov ax, cx
    clc
    pop si
    pop dx
    pop cx
    pop bx
    ret
.next:
    inc cx
    jmp .loop
.full:
    stc
    pop si
    pop dx
    pop cx
    pop bx
    ret

alloc_hint_cl: dw 2

; free_fat12_chain: AX=first cluster
free_fat12_chain:
    push ax
    push dx
.loop:
    cmp ax, 2
    jb .done
    call is_eoc_cluster
    jc .done
    push ax
    call next_fat12_cluster
    mov dx, ax                  ; save next
    pop ax
    push dx
    xor dx, dx
    call set_fat12_cluster
    pop ax
    jmp .loop
.done:
    pop dx
    pop ax
    ret

; find_root_entry_idx: matches sfn_buf in root; returns CF=0, AX=first_cluster, DX=dir_idx
find_root_entry_idx:
    push bx
    push cx
    push si
    push di
    push es
    xor bx, bx
.loop:
    xor ax, ax
    call dir_read_entry
    jc .nf
    mov al, [es:si]
    test al, al
    jz .nf
    cmp al, 0xE5
    je .next
    test byte [es:si + 11], 0x18
    jnz .next
    push bx
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop bx
    je .found
.next:
    inc bx
    jmp .loop
.nf:
    stc
    jmp .ret
.found:
    xor ax, ax
    call dir_read_entry
    jc .nf
    mov dx, bx
    mov ax, [es:si + 26]
    clc
.ret:
    pop es
    pop di
    pop si
    pop cx
    pop bx
    ret

; find_free_root_slot: returns CF=0, DX=slot index (0..disk_root_entries-1)
find_free_root_slot:
    push ax
    push bx
    push si
    push es
    xor bx, bx
.loop:
    xor ax, ax
    call dir_read_entry
    jc .full
    mov al, [es:si]
    test al, al
    jz .ok
    cmp al, 0xE5
    je .ok
    inc bx
    jmp .loop
.ok:
    mov dx, bx
    clc
    jmp .ret
.full:
    stc
.ret:
    pop es
    pop si
    pop bx
    pop ax
    ret

; cl_to_lba_cx: AX = cluster (2..) -> AX = partition-relative LBA, CX = sectors/cluster
; get_hdd_state_for_al: AL=0-based drive -> CF=0, CS:SI=hdd_state_0/1; CF=1 if FDD
get_hdd_state_for_al:
    cmp byte [cs:disk_is_hdd], 1
    jne .no
    cmp al, [cs:hdd_drv_num]
    je .u0
    cmp byte [cs:hdd_drv_num], 0
    jne .no
    cmp byte [cs:hdd2_present], 1
    jne .no
    cmp al, 1
    jne .no
    mov si, hdd_state_1
    clc
    ret
.u0:
    mov si, hdd_state_0
    clc
    ret
.no:
    stc
    ret

; save_hdd_state: saves active disk_* fields into hdd_state_0 (unit 0) or hdd_state_1 (unit 1)
save_hdd_state:
    push ax
    push cx
    push si
    push di
    push ds
    push es
    push cs
    pop ds
    push cs
    pop es
    cld
    mov di, hdd_state_0
    cmp byte [hdd_unit], 1
    jne .copy
    mov di, hdd_state_1
.copy:
    mov si, disk_is_fat16
    mov cx, 22
    rep movsb
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop ax
    ret

; load_hdd_state: AL = unit (0 or 1); loads hdd_state_0/1 into active disk_* fields and sets hdd_unit
load_hdd_state:
    push ax
    push cx
    push si
    push di
    push ds
    push es
    push cs
    pop ds
    push cs
    pop es
    cld
    mov [hdd_unit], al
    mov si, hdd_state_0
    cmp al, 1
    jne .copy
    mov si, hdd_state_1
.copy:
    mov di, disk_is_fat16
    mov cx, 22
    rep movsb
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop ax
    ret

; sync_hdd_for_cur: aligns hdd_unit and active disk_* fields with cur_drive if it is an HDD
sync_hdd_for_cur:
    push ax
    push si
    mov al, [cs:cur_drive]
    call get_hdd_state_for_al
    jc .done
    xor al, al
    cmp si, hdd_state_1
    jne .chk
    mov al, 1
.chk:
    cmp al, [cs:hdd_unit]
    je .done
    call load_hdd_state
.done:
    pop si
    pop ax
    ret

; is_cur_hdd: ZF=1 iff cur_drive is mounted HDD (HDD1 or HDD2)
is_cur_hdd:
    push ax
    push si
    mov al, [cs:cur_drive]
    call get_hdd_state_for_al
    jc .no
    xor al, al                  ; ZF=1
    pop si
    pop ax
    ret
.no:
    mov al, 1
    test al, al                 ; ZF=0
    pop si
    pop ax
    ret

; is_cur_fat16: ZF=1 iff cur_drive is mounted FAT16 HDD (HDD1 or HDD2)
is_cur_fat16:
    push ax
    push si
    mov al, [cs:cur_drive]
    call get_hdd_state_for_al
    jc .no
    cmp byte [cs:si], 1         ; hdd_state[0] = disk_is_fat16
    pop si
    pop ax
    ret
.no:
    mov al, 1
    test al, al                 ; ZF=0
    pop si
    pop ax
    ret

; is_eoc_cluster: AX = cluster -> CF=1 iff EOC (FAT16: >=0xFFF8, FAT12: >=0x0FF8)
is_eoc_cluster:
    call is_cur_fat16
    je .fat16
    cmp ax, 0x0FF8
    jae .yes
    clc
    ret
.fat16:
    cmp ax, 0xFFF8
    jae .yes
    clc
    ret
.yes:
    stc
    ret

; get_cluster_paras: returns AX = cluster size in paragraphs (32*disk_spc on HDD, 0x40 on FDD)
get_cluster_paras:
    push cx
    call is_cur_hdd
    jne .fdd
    xor ah, ah
    mov al, [cs:disk_spc]
    mov cl, 5
    shl ax, cl                  ; * 32 paragraphs (512B/sec)
    pop cx
    ret
.fdd:
    xor ah, ah
    mov al, [cs:fdd_spc]
    mov cl, [cs:fdd_para_shift]
    shl ax, cl
    pop cx
    ret

; calc_mz_load_end: ES = load_base -> CF=0, AX = load_base + resident MZ paras (from e_cp/e_cblp)
; Returns CF=1 if not MZ/ZM, e_cp==0, e_cp>=0800h, or 16-bit overflow.
calc_mz_load_end:
    push bx
    push cx
    mov ax, [es:0x00]
    cmp ax, 0x5A4D
    je .sig_ok
    cmp ax, 0x4D5A
    jne .no
.sig_ok:
    mov cx, [es:0x04]           ; e_cp (512B pages)
    test cx, cx
    jz .no
    cmp cx, 0x0800              ; >= 1 MiB
    jae .no
    dec cx
    mov ax, cx
    mov cl, 5
    shl ax, cl                  ; (e_cp - 1) * 32 paragraphs
    mov bx, [es:0x02]           ; e_cblp
    test bx, bx
    jnz .have_cblp
    mov bx, 512
.have_cblp:
    cmp bx, 512
    jbe .cblp_ok
    mov bx, 512
.cblp_ok:
    add bx, 15
    mov cl, 4
    shr bx, cl                  ; ceil(cblp / 16)
    add ax, bx                  ; resident paragraphs
    jc .no
    mov bx, es
    add ax, bx                  ; load_base + resident paragraphs
    jc .no
    clc
    pop cx
    pop bx
    ret
.no:
    stc
    pop cx
    pop bx
    ret

mz_load_end: dw 0xFFFF

; strip_mz_header: Shift loaded MZ image down over its header (paragraph-by-paragraph, safe for >64 KB EXEs).
; Input: AX = e_cp (512B pages), CX = e_cparhdr (header paragraphs), BX = final image_seg.
; Preserves: AX, BX, CX, DX, SI, DI, DS, ES.
strip_mz_header:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    test cx, cx
    jz .smh_done
    test ax, ax
    jz .smh_done
    shl ax, 1
    shl ax, 1
    shl ax, 1
    shl ax, 1
    shl ax, 1                   ; AX = e_cp * 32 paragraphs
    sub ax, cx
    jbe .smh_done
    mov dx, bx                  ; DX = dst seg (image_seg)
    add cx, bx                  ; CX = src seg (raw_image_seg)
    mov bx, ax                  ; BX = remaining paragraphs
    cld
.smh_loop:
    mov ds, cx
    mov es, dx
    xor si, si
    xor di, di
    push cx
    mov cx, 8                   ; 8 words = 16 bytes (1 paragraph)
    rep movsw
    pop cx
    inc cx
    inc dx
    dec bx
    jnz .smh_loop
.smh_done:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; calc_mz_mcb_next: ES = MZ load_base, CS:exec_seg/exe_ss/exe_sp/mcb_limit_seg set
; Returns AX = clamp(max(exec_seg, exec_seg + e_minalloc, exe_ss + ceil(exe_sp/16)), mcb_limit_seg)
calc_mz_mcb_next:
    push bx
    push cx
    mov ax, [cs:exec_seg]
    mov cx, [cs:mcb_limit_seg]
    cmp ax, cx
    jbe .base_ok
    mov ax, cx
.base_ok:
    ; exec_seg + e_minalloc
    mov bx, [cs:exec_seg]
    add bx, [es:0x0A]           ; e_minalloc
    jc .use_limit
    cmp bx, cx
    ja .use_limit
    cmp bx, ax
    jbe .chk_stk
    mov ax, bx
.chk_stk:
    ; exe_ss + ceil(exe_sp / 16)
    mov bx, [cs:exe_sp]
    add bx, 15
    jnc .sp_shr
    mov bx, 0x1000              ; full 64 KiB if SP >= FFF1h
    jmp .sp_add_ss
.sp_shr:
    push cx
    mov cl, 4
    shr bx, cl
    pop cx
.sp_add_ss:
    add bx, [cs:exe_ss]
    jc .use_limit
    cmp bx, cx
    ja .use_limit
    cmp bx, ax
    jbe .done
    mov ax, bx
    jmp .done
.use_limit:
    mov ax, cx
.done:
    pop cx
    pop bx
    ret

; validate_mz_image: ES = load_base, AX = loaded_paras -> CF=0 valid, CF=1 truncated/invalid
validate_mz_image:
    push ax
    push bx
    push cx
    push dx
    cmp ax, 2
    jb .bad
    mov bx, [es:0x08]           ; e_cparhdr
    cmp bx, ax
    ja .bad
    mov cx, [es:0x04]           ; e_cp (512B pages)
    test cx, cx
    jz .chk_reloc
    cmp cx, 0x0800              ; >= 1 MiB cannot fit in conventional memory
    jae .bad
    dec cx
    push ax
    mov ax, cx
    mov cl, 5
    shl ax, cl                  ; (e_cp - 1) * 32 paragraphs
    mov bx, [es:0x02]           ; e_cblp
    test bx, bx
    jnz .have_cblp
    mov bx, 512
.have_cblp:
    cmp bx, 512
    jbe .cblp_ok
    mov bx, 512
.cblp_ok:
    add bx, 15
    mov cl, 4
    shr bx, cl                  ; ceil(cblp / 16)
    add ax, bx                  ; AX = need_paras
    mov dx, ax
    pop ax
    cmp ax, dx
    jb .bad
.chk_reloc:
    mov cx, [es:0x06]           ; e_crlc
    test cx, cx
    jz .ok
    mov bx, ax                  ; BX = loaded_paras
    mov ax, cx
    shl ax, 1
    jc .bad
    shl ax, 1
    jc .bad
    add ax, [es:0x18]           ; + e_lfarlc
    jc .bad
    add ax, 15
    jc .bad
    mov cl, 4
    shr ax, cl                  ; AX = reloc table end in paragraphs
    cmp ax, bx
    ja .bad
.ok:
    clc
    jmp .out
.bad:
    stc
.out:
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; get_cluster_bytes: returns AX = cluster size in bytes (512*disk_spc on HDD, 1024 on 2HD FDD)
get_cluster_bytes:
    push cx
    call is_cur_hdd
    jne .fdd
    xor ah, ah
    mov al, [cs:disk_spc]
    mov cl, 9
    shl ax, cl                  ; * 512 bytes/sector
    pop cx
    ret
.fdd:
    xor ah, ah
    mov al, [cs:fdd_spc]
    mov cl, [cs:fdd_bps_shift]
    shl ax, cl
    pop cx
    ret

; advance_exec_seg: advances exec_seg by 1 cluster (512B*spc on HDD, 1024B on 2HD FDD)
advance_exec_seg:
    push ax
    push cx
    call is_cur_hdd
    jne .fdd
    xor ah, ah
    mov al, [cs:disk_spc]
    mov cl, 5
    shl ax, cl                  ; * 32 paragraphs (512B/sec)
    add [cs:exec_seg], ax
    pop cx
    pop ax
    ret
.fdd:
    xor ah, ah
    mov al, [cs:fdd_spc]
    mov cl, [cs:fdd_para_shift]
    shl ax, cl
    add [cs:exec_seg], ax
    pop cx
    pop ax
    ret

cl_to_lba_cx:
    sub ax, 2
    call is_cur_hdd
    je .hdd
    push dx
    xor ch, ch
    mov cl, [cs:fdd_spc]
    mul cx
    add ax, [cs:fdd_data_lba]
    xor ch, ch
    mov cl, [cs:fdd_spc]
    pop dx
    ret
.hdd:
    push dx
    xor ch, ch
    mov cl, [cs:disk_spc]
    mul cx                      ; AX = (cl - 2) * spc
    add ax, [cs:disk_data_lba]
    xor ch, ch
    mov cl, [cs:disk_spc]
    pop dx
    ret

; init_hdd_bpb: parses partition BPB at disk_part_lba when disk_is_hdd == 1,
; or probes IDE HDD (DA/UA=0x80) on FDD boot and mounts first active partition as C:.
init_hdd_bpb:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    cmp byte [cs:disk_is_hdd], 1
    je .have_hdd
    ; FDD boot: probe BIOS IDE geometry cache (0000:05F2=heads, 0000:05F4=spt)
    xor ax, ax
    mov ds, ax
    mov bx, [0x05F2]            ; heads
    mov si, [0x05F4]            ; spt
    test bx, bx
    jz .pop_done
    test si, si
    jz .pop_done
    ; Read LBA 1 (PC-98 partition table) into TMP_SEG:0000 via INT 1Bh IDE LBA
    push bx
    push si
    mov ax, TMP_SEG
    mov es, ax
    xor bp, bp
    mov bx, 512
    mov cx, 1                   ; LBA 1
    xor dx, dx
    mov ax, 0x0600              ; AL=00h (IDE), AH=06h (READ)
    int 0x1B
    pop si
    pop bx
    jc .pop_done
    ; Scan 16 partition entries (32B each) for first active (mid != 0)
    mov ax, TMP_SEG
    mov es, ax
    xor di, di
    mov cx, 16
.probe_pt:
    test byte [es:di], 0x7F
    jnz .probe_pt_ok
    add di, 32
    loop .probe_pt
    jmp .pop_done
.probe_pt_ok:
    ; part_lba = (cyl * heads + head) * spt + sec
    mov ax, [es:di + 10]
    mul bx
    xor ch, ch
    mov cl, [es:di + 9]
    add ax, cx
    mul si
    mov cl, [es:di + 8]
    add ax, cx
    mov [cs:disk_part_lo], ax
    mov word [cs:disk_part_hi], 0
    mov byte [cs:disk_is_hdd], 1
    mov byte [cs:hdd_drv_num], 2    ; mount as C:
    mov byte [cs:num_drives], 3
    jmp .read_bpb
.have_hdd:
    mov byte [cs:hdd_drv_num], 0    ; booted from HDD -> A:
    mov byte [cs:num_drives], 2
    mov byte [cs:hdd_unit], 0
.read_bpb:
    ; Temporarily select hdd_drv_num so fd_read_sectors routes to HDD
    mov al, [cs:cur_drive]
    push ax
    mov al, [cs:hdd_drv_num]
    mov [cs:cur_drive], al
    xor ax, ax                  ; LBA 0 of partition = BPB
    mov cx, 1
    mov dx, TMP_SEG
    call fd_read_sectors
    pop ax
    mov [cs:cur_drive], al
    jc .pop_done
    call .parse_tmp_bpb
    call save_hdd_state         ; save HDD1 state into hdd_state_0
    ; Probe IDE slave HDD2 (AL=0x01) when booted from HDD1 (A:)
    cmp byte [cs:hdd_drv_num], 0
    jne .pop_done
    call .probe_hdd2
    xor al, al
    call load_hdd_state         ; restore HDD1 (unit 0) as active state
    jmp .pop_done

.probe_hdd2:
    xor ax, ax
    mov ds, ax
    mov bx, [0x05E8]            ; IDE slave (unit 1) heads
    mov si, [0x05EA]            ; IDE slave (unit 1) spt
    test bx, bx
    jz .hdd2_ret
    test si, si
    jz .hdd2_ret
    push bx
    push si
    mov ax, TMP_SEG
    mov es, ax
    xor bp, bp
    mov bx, 512
    mov cx, 1                   ; LBA 1 (PC-98 partition table)
    xor dx, dx
    mov ax, 0x0601              ; AL=01h (IDE slave), AH=06h (READ)
    int 0x1B
    pop si
    pop bx
    jc .hdd2_ret
    mov ax, TMP_SEG
    mov es, ax
    xor di, di
    mov cx, 16
.hdd2_pt:
    mov ax, [es:di]             ; MID/SID
    test ax, ax
    jnz .hdd2_pt_ok
    add di, 32
    loop .hdd2_pt
    jmp .hdd2_ret
.hdd2_pt_ok:
    mov ax, [es:di + 10]        ; start cylinder
    mul bx                      ; * heads
    xor ch, ch
    mov cl, [es:di + 9]         ; + head
    add ax, cx
    mul si                      ; * spt
    mov cl, [es:di + 8]         ; + sec
    add ax, cx
    mov [cs:disk_part_lo], ax
    mov word [cs:disk_part_hi], 0
    ; Read HDD2 partition BPB at LBA part_lba
    mov cx, ax
    xor dx, dx
    mov ax, TMP_SEG
    mov es, ax
    xor bp, bp
    mov bx, 512
    mov ax, 0x0601              ; AL=01h (IDE slave), AH=06h (READ)
    int 0x1B
    jc .hdd2_ret
    ; Validate FAT12/FAT16 BPB signature & geometry
    mov ax, TMP_SEG
    mov es, ax
    cmp word [es:0x1FE], 0xAA55
    jne .hdd2_ret
    cmp word [es:0x0B], 512
    jne .hdd2_ret
    cmp byte [es:0x0D], 0
    je .hdd2_ret
    cmp byte [es:0x10], 0
    je .hdd2_ret
    cmp word [es:0x11], 0
    je .hdd2_ret
    cmp word [es:0x16], 0
    je .hdd2_ret
    mov byte [cs:hdd_unit], 1
    call .parse_tmp_bpb
    call save_hdd_state         ; save HDD2 state into hdd_state_1
    mov byte [cs:hdd2_present], 1
.hdd2_ret:
    ret

.parse_tmp_bpb:
    push cs
    pop ds
    mov ax, TMP_SEG
    mov es, ax
    mov al, [es:0x0D]           ; sectors_per_cluster
    mov [cs:disk_spc], al
    mov ax, [es:0x0E]           ; reserved_sectors = fat1_lba
    mov [cs:disk_fat_lba], ax
    mov bx, [es:0x16]           ; sectors_per_fat
    mov [cs:disk_fat_secs], bx
    add ax, bx
    mov [cs:disk_fat2_lba], ax
    mov ax, [es:0x16]
    xor ch, ch
    mov cl, [es:0x10]           ; num_fats
    mul cx
    add ax, [cs:disk_fat_lba]
    mov [cs:disk_root_lba], ax
    mov bx, [es:0x11]           ; root_entries
    mov [cs:disk_root_entries], bx
    mov ax, bx
    mov cl, 5
    shl ax, cl
    add ax, 511
    mov cl, 9
    shr ax, cl
    mov [cs:disk_root_secs], ax
    add ax, [cs:disk_root_lba]
    mov [cs:disk_data_lba], ax
    ; Clamp buffered root dir sector count to fit ROOT_SEG (6KB = 12 x 512B sectors)
    ; FAT16 uses a 512B single-sector cache in FAT_SEG (no 2KB cluster limit!)
    cmp word [cs:disk_root_secs], 12
    jbe .root_ok
    mov word [cs:disk_root_secs], 12
.root_ok:
    mov word [cs:hdd_fat_cached_sec], 0xFFFF
    mov byte [cs:hdd_fat_sec_dirty], 0
    ; Compute disk_max_cl from BPB total_sectors16, or total_sectors32 ([es:0x20]) for >32 MiB FAT16
    mov ax, [es:0x13]           ; total_sectors16
    xor dx, dx
    test ax, ax
    jnz .have_tot
    mov ax, [es:0x20]           ; total_sectors32 lo
    mov dx, [es:0x22]           ; total_sectors32 hi
    test ax, ax
    jnz .have_tot
    test dx, dx
    jnz .have_tot
    mov ax, 0xFFF0
.have_tot:
    sub ax, [cs:disk_data_lba]
    sbb dx, 0
    jc .max_default
    xor ch, ch
    mov cl, [cs:disk_spc]
    test cx, cx
    jz .max_default
    cmp dx, cx                  ; avoid #DE when quotient >= 65536
    jae .max_cap
    div cx
    cmp ax, 0xFFF0
    jae .max_cap
    add ax, 2
    mov [cs:disk_max_cl], ax
    jmp .max_done
.max_cap:
    mov word [cs:disk_max_cl], 0xFFF0
    jmp .max_done
.max_default:
    mov word [cs:disk_max_cl], 4096
.max_done:
    mov byte [cs:disk_is_fat16], 0
    cmp word [es:0x16], 12
    jbe .parse_done
    mov byte [cs:disk_is_fat16], 1
.parse_done:
    ret
.pop_done:
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
.done:
    ret

; fd_read_sectors: AX=LBA, CX=count, DX=dest_seg
;   FDD 3-mode: dynamic fdd_spt / fdd_heads / fdd_n / fdd_bps_shift / fdd_para_shift
;   HDD IDE: LBA form (AL=00h, AH=06h), part_lba+AX, 512B/sector (SPEC-0030)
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
    call is_cur_hdd
    je .hdd_loop
.loop:
    test si, si
    jz .ok
    mov ax, di
    xor dx, dx
    mov bx, [cs:fdd_spt]
    div bx                      ; AX=track, DX=sec0 (0..spt-1)
    mov bl, dl
    inc bl                      ; BL = sector (1-based)
    ; chunk = min(SI, spt - sec0) sectors within the current track
    mov cx, [cs:fdd_spt]
    sub cx, dx
    cmp cx, si
    jbe .r_chunk_ok
    mov cx, si
.r_chunk_ok:
    push cx                     ; save chunk sector count
    xor dx, dx
    mov bp, [cs:fdd_heads]
    div bp                      ; AX=cyl, DX=head
    mov cl, al                  ; CL=cyl
    mov dh, dl                  ; DH=head
    mov dl, bl                  ; DL=sector
    pop bx                      ; BX=chunk
    push bx
    push cx
    mov cl, [cs:fdd_bps_shift]
    shl bx, cl                  ; BX = chunk * bps
    pop cx
    mov ch, [cs:fdd_n]          ; N=3 (1024B) or N=2 (512B)
    call get_int1b_dev
    mov ah, 0x56                ; PC-98 INT 1Bh: MFM + Seek + READ
    xor bp, bp
    int 0x1B
    pop cx                      ; CX = chunk
    jc .err

    add di, cx
    sub si, cx
    mov ax, cx
    mov cl, [cs:fdd_para_shift] ; 6 (1024B) or 5 (512B)
    shl ax, cl
    mov bx, es
    add bx, ax
    mov es, bx
    jmp .loop
.hdd_loop:
    test si, si
    jz .ok
    ; Batch up to 64 sectors (32 KB) per IDE INT 1Bh call
    mov cx, si
    cmp cx, 64
    jbe .rh_chunk_ok
    mov cx, 64
.rh_chunk_ok:
    push cx                     ; save chunk
    mov bx, cx
    push cx
    mov cl, 9
    shl bx, cl                  ; BX = chunk * 512 bytes
    pop cx
    mov cx, di
    add cx, [cs:disk_part_lo]
    mov dx, [cs:disk_part_hi]
    adc dx, 0
    mov ah, 0x06                ; AH=06h READ
    mov al, [cs:hdd_unit]       ; AL=unit (0=HDD1, 1=HDD2)
    xor bp, bp
    int 0x1B
    pop cx                      ; CX = chunk
    jc .err
    add di, cx
    sub si, cx
    mov ax, cx
    mov cl, 5                   ; * 32 paragraphs (512B/sec)
    shl ax, cl
    mov bx, es
    add bx, ax
    mov es, bx
    jmp .hdd_loop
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

; ============================================================================
; CONFIG.SYS & AUTOEXEC.BAT Loaders (Phase 3.9, SPEC-0010)
; ============================================================================

; load_root_file_tmp: SI = ASCIIZ name, DI = default ext
; Loads up to 4096 bytes into TMP_SEG:0000; returns CF=0, CX=bytes_loaded or CF=1.
load_root_file_tmp:
    mov word [tmp_cache_cl], 0
    call parse_sfn_name
    call load_fat_and_root
    jc .fail
    call find_root_entry
    jc .fail
    ; AX = first cluster, DX = size_lo
    cmp dx, 4096
    jbe .sz_ok
    mov dx, 4096
.sz_ok:
    mov [cfg_total_len], dx
    mov word [exec_seg], TMP_SEG
.ld_loop:
    cmp ax, 2
    jb .ok
    call is_eoc_cluster
    jc .ok
    push ax
    call cl_to_lba_cx
    mov dx, [exec_seg]
    call fd_read_sectors
    pop ax
    jc .fail
    call advance_exec_seg
    call next_fat12_cluster
    jmp .ld_loop
.ok:
    mov cx, [cfg_total_len]
    clc
    ret
.fail:
    stc
    ret

; read_tmp_line: reads next line from TMP_SEG:cfg_pos up to cfg_total_len
; into cmd_buf (NUL terminated). Returns CF=1 on EOF.
read_tmp_line:
    mov si, [cfg_pos]
    cmp si, [cfg_total_len]
    jae .eof
    xor bx, bx
    push es
    mov ax, TMP_SEG
    mov es, ax
.loop:
    cmp si, [cfg_total_len]
    jae .end
    mov al, [es:si]
    inc si
    cmp al, 0x0D
    je .loop
    cmp al, 0x0A
    je .end
    cmp al, 0x1A
    je .ctrl_z
    cmp bx, CMD_MAX - 1
    jae .loop
    mov [cmd_buf + bx], al
    inc bx
    jmp .loop
.ctrl_z:
    mov si, [cfg_total_len]
    test bx, bx
    jz .eof_pop
.end:
    pop es
    mov [cfg_pos], si
    mov byte [cmd_buf + bx], 0
    clc
    ret
.eof_pop:
    pop es
    mov [cfg_pos], si
.eof:
    stc
    ret

; Uppercase cmd_buf in-place into tok_buf (max 75 chars)
uppercase_cmd_to_tok:
    push si
    push di
    mov si, cmd_buf
    mov di, bat_line_buf
.l:
    lodsb
    cmp al, 'a'
    jb .ok
    cmp al, 'z'
    ja .ok
    sub al, 32
.ok:
    stosb
    test al, al
    jnz .l
    pop di
    pop si
    ret

process_config_sys:
    mov si, fname_config_sys
    mov di, ext_empty
    call load_root_file_tmp
    jc .done
    mov word [cfg_pos], 0
.next_line:
    call read_tmp_line
    jc .done
    call uppercase_cmd_to_tok
    mov si, bat_line_buf
    ; Skip leading spaces
.sk:
    lodsb
    cmp al, ' '
    je .sk
    dec si
    test al, al
    jz .next_line
    cmp al, ';'
    je .next_line

    ; Skip REM comments
    mov di, str_rem
    call prefix_eq
    jnc .next_line
    ; Check "FILES=<n>" and "BUFFERS=<n>" (with optional spaces around '=')
    mov di, str_files
    call prefix_eq
    jnc .set_files
    mov di, str_buffers
    call prefix_eq
    jnc .set_buffers
    ; Check "XMS=OFF" / "XMS=ON"
    mov di, str_xms_off
    call prefix_eq
    jnc .set_xms_off
    mov di, str_xms_on
    call prefix_eq
    jnc .set_xms_on
    mov di, str_ems_off
    call prefix_eq
    jnc .set_ems_off
    mov di, str_ems_on
    call prefix_eq
    jnc .set_ems_on
    mov di, str_mouse_off
    call prefix_eq
    jnc .set_mouse_off
    mov di, str_mouse_on
    call prefix_eq
    jnc .set_mouse_on
    mov di, str_shell_cmd
    call prefix_eq
    jnc .set_shell_com
    mov di, str_devicehigh
    call prefix_eq
    jnc .add_devicehigh
    mov di, str_device
    call prefix_eq
    jnc .add_device
    jmp .next_line

.set_xms_off:
    mov byte [cfg_xms], 0
    jmp .next_line
.set_xms_on:
    mov byte [cfg_xms], 1
    jmp .next_line
.set_ems_off:
    mov byte [cfg_ems], 0
    jmp .next_line
.set_ems_on:
    mov byte [cfg_ems], 1
    jmp .next_line
.set_mouse_off:
    mov byte [cfg_mouse], 0
    jmp .next_line
.set_mouse_on:
    mov byte [cfg_mouse], 1
    jmp .next_line
.set_shell_com:
    mov byte [cfg_shell_com], 1
    jmp .next_line
.add_devicehigh:
    mov byte [cfg_dev_high_tmp], 1
    add si, 10                  ; skip "DEVICEHIGH"
    jmp .add_dev_common
.add_device:
    mov byte [cfg_dev_high_tmp], 0
    add si, 6                   ; skip "DEVICE"
.add_dev_common:
    ; Parse optional spaces, '=', optional spaces, then store line in cfg_dev_list
.dev_sk1:
    lodsb
    cmp al, ' '
    je .dev_sk1
    cmp al, '='
    jne .next_line
.dev_sk2:
    lodsb
    cmp al, ' '
    je .dev_sk2
    dec si
    cmp byte [si], 0
    je .next_line
    mov al, [cfg_dev_count]
    cmp al, DEV_MAX_COUNT
    jae .next_line
    xor ah, ah
    mov bx, ax
    mov dl, [cfg_dev_high_tmp]
    mov [cfg_dev_high + bx], dl
    mov cx, DEV_STRIDE
    mul cx
    mov di, cfg_dev_list
    add di, ax
    push es
    push cs
    pop es
    mov cx, DEV_STRIDE - 1
.dev_cp:
    lodsb
    stosb
    test al, al
    jz .dev_cp_done
    loop .dev_cp
    mov byte [es:di], 0
.dev_cp_done:
    pop es
    inc byte [cfg_dev_count]
    jmp .next_line
.set_files:
    add si, 5                   ; skip "FILES"
    call parse_cfg_eq_u8
    jc .next_line
    cmp al, 8
    jae .files_min_ok
    mov al, 8
.files_min_ok:
    mov [cfg_files], al
    jmp .next_line
.set_buffers:
    add si, 7                   ; skip "BUFFERS"
    call parse_cfg_eq_u8
    jc .next_line
    cmp al, 1
    jae .bufs_min_ok
    mov al, 1
.bufs_min_ok:
    mov [cfg_buffers], al
    jmp .next_line
.done:
    call load_config_devices
    ; Zero hist_buf after reusing it for one-shot CONFIG.SYS DEVICE= queue
    push es
    push cs
    pop es
    mov di, hist_buf
    xor ax, ax
    mov cx, (HIST_COUNT * HIST_STRIDE) / 2
    rep stosw
    pop es
    ret

; umb_init: probe contiguous writable RAM in D000..D7FF (or C000..D7FF when EMS=OFF).
umb_init:
    push ax
    push dx
    push es
    mov dx, 0xD000
    cmp byte [cfg_ems], 0
    jne .ui_start
    mov dx, 0xC000
.ui_start:
    mov [umb_cur_seg], dx
    mov [umb_end_seg], dx
.ui_loop:
    cmp dx, 0xD800
    jae .ui_done
    mov es, dx
    mov ax, [es:0]
    cmp ax, 0xAA55              ; expansion ROM signature
    je .ui_done
    ; Strict two-pattern probe at both start (+0000) and end (+0FFE) of 4KB page
    ; to reject open-bus / floating-bus / partial MMIO windows on real PC-98 / NP2.
    push bx
    mov bx, [es:0x0FFE]
    mov word [es:0], 0x5AA5
    mov word [es:0x0FFE], 0xA55A
    cmp word [es:0], 0x5AA5
    jne .ui_fail_restore
    cmp word [es:0x0FFE], 0xA55A
    jne .ui_fail_restore
    mov word [es:0], 0xA55A
    mov word [es:0x0FFE], 0x5AA5
    cmp word [es:0], 0xA55A
    jne .ui_fail_restore
    cmp word [es:0x0FFE], 0x5AA5
    jne .ui_fail_restore
    mov [es:0], ax
    mov [es:0x0FFE], bx
    pop bx
    add dx, 0x0100              ; +4KB
    mov [umb_end_seg], dx
    jmp .ui_loop
.ui_fail_restore:
    mov [es:0], ax
    mov [es:0x0FFE], bx
    pop bx
.ui_done:
    pop es
    pop dx
    pop ax
    ret

; load_config_devices: load & INIT all queued CONFIG.SYS DEVICE=/DEVICEHIGH= drivers.
load_config_devices:
    cmp byte [cfg_dev_count], 0
    je .lcd_done
    call umb_init
    xor bx, bx
.lcd_loop:
    mov al, [cfg_dev_count]
    xor ah, ah
    cmp bx, ax
    jae .lcd_done
    push bx
    mov al, [cfg_dev_high + bx]
    mov [dev_cur_high], al
    mov ax, bx
    mov cx, DEV_STRIDE
    mul cx
    mov si, cfg_dev_list
    add si, ax
    call load_one_device
    pop bx
    inc bx
    jmp .lcd_loop
.lcd_done:
    call kick_con_device
    ret

; kick_con_device: if a CONFIG.SYS driver registered a "CON     " char device,
; issue a 0-byte OUTPUT (cmd=8) request so drivers that defer second-stage init
; until the first CON call (e.g. ATOK6A.SYS hooking INT 6Fh over ATOK6B.SYS) run.
kick_con_device:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Walk NUL device chain (sysvars_tbl + 0x22) for "CON     " (char device)
    les bx, [sysvars_tbl + 0x22]
    mov cx, 16
.kcd_walk:
    cmp bx, 0xFFFF
    je .kcd_out
    test word [es:bx + 4], 0x8000
    jz .kcd_next
    push cx
    push si
    push di
    mov si, str_con_name
    lea di, [bx + 10]
    mov cx, 8
    repe cmpsb
    pop di
    pop si
    pop cx
    je .kcd_found
.kcd_next:
    les bx, [es:bx]
    loop .kcd_walk
    jmp .kcd_out

.kcd_found:
    ; Save strategy/interrupt far pointers for found CON driver
    mov ax, [es:bx + 6]
    mov [dev_strat_ptr], ax
    mov [dev_strat_ptr + 2], es
    mov ax, [es:bx + 8]
    mov [dev_intr_ptr], ax
    mov [dev_intr_ptr + 2], es
    mov [dev_load_seg], es

    ; Build 22-byte OUTPUT (cmd=8) request header with count=0 in dev_req_hdr
    push cs
    pop es
    mov di, dev_req_hdr
    xor ax, ax
    mov cx, 11
    rep stosw
    mov byte [dev_req_hdr + 0], 22
    mov byte [dev_req_hdr + 2], 8       ; OUTPUT
    mov word [dev_req_hdr + 0x0E], dev_path_buf
    mov [dev_req_hdr + 0x10], cs
    mov word [dev_req_hdr + 0x12], 0    ; count = 0

    ; Issue 12 zero-byte OUTPUT requests (ATOK6A defers 2nd-stage INT 6Fh init until 10th CON call)
    mov cx, 12
.kcd_kick_loop:
    push cx
    push ds
    push es
    push cs
    pop es
    mov bx, dev_req_hdr
    mov ds, [cs:dev_load_seg]
    call far [cs:dev_strat_ptr]
    call far [cs:dev_intr_ptr]
    pop es
    pop ds
    push cs
    pop ds
    push cs
    pop es
    cld
    pop cx
    loop .kcd_kick_loop

.kcd_out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; load_one_device: DS=ES=CS, SI -> "path [args]" NUL-terminated string.
load_one_device:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    ; Split SI into dev_path_buf (NUL-terminated) and copy full line ("path args\r") to dev_args_buf
    push cs
    pop es
    mov di, dev_path_buf
    mov cx, 63
.lod_p_skip:
    lodsb
    cmp al, ' '
    je .lod_p_skip
    cmp al, 0x09
    je .lod_p_skip
    dec si
    push si                     ; save start of full "path [args]" line for dev_args_buf
.lod_p_cp:
    lodsb
    test al, al
    jz .lod_p_end_nul
    cmp al, ' '
    je .lod_p_end
    cmp al, 0x09
    je .lod_p_end
    test cx, cx
    jz .lod_p_cp
    stosb
    dec cx
    jmp .lod_p_cp
.lod_p_end_nul:
    dec si
.lod_p_end:
    mov byte [es:di], 0
    pop si
    cmp byte [dev_path_buf], 0
    je .lod_out

    ; Copy full "path [args]" line to dev_args_buf, CR-terminated (MS-DOS INIT contract)
    mov di, dev_args_buf
    mov cx, 63
.lod_a_cp:
    lodsb
    test al, al
    jz .lod_a_end
    test cx, cx
    jz .lod_a_end
    stosb
    dec cx
    jmp .lod_a_cp
.lod_a_end:
    mov byte [es:di], 0x0D
    mov byte [es:di + 1], 0

    ; Open driver file read-only via INT 21h AX=3D00h
    mov ax, 0x3D00
    mov dx, dev_path_buf
    int 0x21
    jc .lod_out
    mov [dev_file_hdl], ax

    ; Query file size via LSEEK END (AX=4202h)
    mov bx, ax
    mov ax, 0x4202
    xor cx, cx
    xor dx, dx
    int 0x21
    jc .lod_close
    mov [dev_size_lo], ax
    mov [dev_size_hi], dx
    or ax, dx
    jz .lod_close

    ; Seek back to offset 0 (AX=4200h)
    mov bx, [dev_file_hdl]
    mov ax, 0x4200
    xor cx, cx
    xor dx, dx
    int 0x21
    jc .lod_close

    ; Compute paragraphs needed = ceil(size / 16)
    mov ax, [dev_size_lo]
    mov dx, [dev_size_hi]
    add ax, 15
    adc dx, 0
    cmp dx, 0x0009              ; sanity cap (< 576 KB)
    jae .lod_close
    mov cx, 4
.lod_shr:
    shr dx, 1
    rcr ax, 1
    loop .lod_shr
    test ax, ax
    jz .lod_close
    ; Reserve headroom for driver BSS past EOF so it never overlaps FAT_SEG (9800h):
    ; - Drivers >= 32KB (e.g. ATOK6A.SYS 54KB with BSS at FAA7h): reserve full 64KB (0x1000 paras).
    ; - Smaller drivers (e.g. ATOK6B.SYS 21KB, CACHE.SYS 7KB): reserve file size + 8KB (0x0200 paras)
    ;   so large apps like Ichitaro (JXW) keep enough conventional memory.
    cmp ax, 0x0800
    jb .lod_small_pad
    cmp ax, 0x1000
    jae .lod_para_ok
    mov ax, 0x1000
    jmp .lod_para_ok
.lod_small_pad:
    add ax, 0x0200
.lod_para_ok:

    ; Try UMB pool first when loaded via DEVICEHIGH=
    mov byte [dev_in_umb], 0
    cmp byte [dev_cur_high], 1
    jne .lod_alloc_conv
    mov dx, [umb_end_seg]
    sub dx, [umb_cur_seg]
    jb .lod_alloc_conv
    cmp dx, ax
    jb .lod_alloc_conv
    mov dx, [umb_cur_seg]
    mov [dev_saved_umb], dx
    mov [dev_load_seg], dx
    add dx, ax
    mov [umb_cur_seg], dx
    mov byte [dev_in_umb], 1
    jmp .lod_alloc_ok

.lod_alloc_conv:
    ; Reserve from top of conventional memory (mcb_limit_seg)
    mov dx, [mcb_limit_seg]
    mov [dev_saved_mcb_limit], dx
    sub dx, ax
    jc .lod_close
    cmp dx, PSP_SEG + 0x0100
    jb .lod_close
    mov [dev_load_seg], dx
    mov [mcb_limit_seg], dx
.lod_alloc_ok:

    ; Read file into dev_load_seg:0000 in <= 0x8000-byte chunks
    mov ax, [dev_load_seg]
    mov [dev_read_seg], ax
    mov ax, [dev_size_lo]
    mov [dev_read_rem_lo], ax
    mov ax, [dev_size_hi]
    mov [dev_read_rem_hi], ax
.lod_rd_loop:
    mov ax, [dev_read_rem_lo]
    or ax, [dev_read_rem_hi]
    jz .lod_rd_done
    mov cx, 0x8000
    cmp word [dev_read_rem_hi], 0
    jne .lod_rd_go
    cmp [dev_read_rem_lo], cx
    jae .lod_rd_go
    mov cx, [dev_read_rem_lo]
.lod_rd_go:
    push ds
    mov bx, [cs:dev_file_hdl]
    mov ds, [cs:dev_read_seg]
    xor dx, dx
    mov ah, 0x3F
    int 0x21
    pop ds
    jc .lod_restore_close
    test ax, ax
    jz .lod_rd_done
    sub [dev_read_rem_lo], ax
    sbb word [dev_read_rem_hi], 0
    mov cx, ax
    shr cx, 1
    shr cx, 1
    shr cx, 1
    shr cx, 1
    add [dev_read_seg], cx
    jmp .lod_rd_loop
.lod_rd_done:
    mov bx, [dev_file_hdl]
    mov ah, 0x3E
    int 0x21

    ; Build 26-byte INIT request header in dev_req_hdr
    push cs
    pop es
    mov di, dev_req_hdr
    xor ax, ax
    mov cx, 13
    rep stosw
    mov byte [dev_req_hdr + 0], 26      ; header length
    mov byte [dev_req_hdr + 1], 0       ; unit 0
    mov byte [dev_req_hdr + 2], 0       ; command INIT
    mov word [dev_req_hdr + 0x0E], 0    ; break offset = 0
    mov ax, [dev_load_seg]
    mov [dev_req_hdr + 0x10], ax        ; break seg = load_seg
    mov word [dev_req_hdr + 0x12], dev_args_buf
    mov [dev_req_hdr + 0x14], cs        ; cmdline far ptr
    mov byte [dev_req_hdr + 0x16], 0    ; first drive number

    ; Read strategy and interrupt far entry points from dev_load_seg:0000
    mov es, [dev_load_seg]
    mov ax, [es:6]
    mov [dev_strat_ptr], ax
    mov [dev_strat_ptr + 2], es
    mov ax, [es:8]
    mov [dev_intr_ptr], ax
    mov [dev_intr_ptr + 2], es

    ; Call strategy(ES:BX = request header), then interrupt() with DS = driver seg
    push ds
    push es
    push cs
    pop es
    mov bx, dev_req_hdr
    mov ds, [cs:dev_load_seg]
    call far [cs:dev_strat_ptr]
    call far [cs:dev_intr_ptr]
    pop es
    pop ds
    push cs
    pop ds
    push cs
    pop es
    cld

    ; Check error bit (bit 15 of status) or zero resident size
    test word [dev_req_hdr + 3], 0x8000
    jnz .lod_restore_only
    mov ax, [dev_req_hdr + 0x0E]
    test ax, ax
    jnz .lod_link
    mov ax, [dev_req_hdr + 0x10]
    cmp ax, [dev_load_seg]
    je .lod_restore_only

.lod_link:
    ; When resident in UMB, trim umb_cur_seg down to driver break_addr if smaller
    cmp byte [dev_in_umb], 1
    jne .lod_link_walk
    mov ax, [dev_req_hdr + 0x0E]
    add ax, 15
    rcr ax, 1
    shr ax, 1
    shr ax, 1
    shr ax, 1
    add ax, [dev_req_hdr + 0x10]
    cmp ax, [dev_load_seg]
    jbe .lod_link_walk
    cmp ax, [umb_cur_seg]
    jae .lod_link_walk
    mov [umb_cur_seg], ax
.lod_link_walk:
    ; Find tail header of newly loaded driver chain (safety limit 16 hops)
    mov es, [dev_load_seg]
    xor bx, bx
    mov cx, 16
.lod_tail:
    cmp word [es:bx], 0xFFFF
    je .lod_tail_found
    les bx, [es:bx]
    loop .lod_tail
.lod_tail_found:
    ; tail.next = NUL.next; NUL.next = dev_load_seg:0000
    mov ax, [cs:sysvars_tbl + 0x22]
    mov dx, [cs:sysvars_tbl + 0x24]
    mov [es:bx], ax
    mov [es:bx + 2], dx
    mov word [cs:sysvars_tbl + 0x22], 0x0000
    mov ax, [cs:dev_load_seg]
    mov [cs:sysvars_tbl + 0x24], ax
    jmp .lod_out

.lod_restore_close:
    call lod_restore_mem
.lod_close:
    mov bx, [dev_file_hdl]
    mov ah, 0x3E
    int 0x21
    jmp .lod_out
.lod_restore_only:
    call lod_restore_mem
.lod_out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

lod_restore_mem:
    cmp byte [dev_in_umb], 1
    je .lrm_umb
    mov ax, [dev_saved_mcb_limit]
    mov [mcb_limit_seg], ax
    ret
.lrm_umb:
    mov ax, [dev_saved_umb]
    mov [umb_cur_seg], ax
    ret

; parse_cfg_eq_u8: DS:SI points after keyword (e.g. "FILES" / "BUFFERS")
; Parses optional spaces, '=', optional spaces, decimal integer -> AL (clamped 0..255), CF=0
; Returns CF=1 if '=' or digit missing.
parse_cfg_eq_u8:
    push bx
    push cx
    push dx
.sk1:
    lodsb
    cmp al, ' '
    je .sk1
    cmp al, '='
    jne .bad
.sk2:
    lodsb
    cmp al, ' '
    je .sk2
    dec si
    xor bx, bx                  ; accumulator
    xor cx, cx                  ; digit count
.dig:
    lodsb
    cmp al, '0'
    jb .end_dig
    cmp al, '9'
    ja .end_dig
    sub al, '0'
    xor ah, ah
    push ax
    mov ax, bx
    mov dx, 10
    mul dx
    pop dx
    add ax, dx
    cmp ax, 255
    jbe .acc_ok
    mov ax, 255
.acc_ok:
    mov bx, ax
    inc cx
    jmp .dig
.end_dig:
    test cx, cx
    jz .bad
    mov al, bl
    clc
    pop dx
    pop cx
    pop bx
    ret
.bad:
    stc
    pop dx
    pop cx
    pop bx
    ret

process_autoexec_bat:
    mov si, fname_autoexec
    mov di, ext_empty
    call load_root_file_tmp
    jc .done
    mov word [cfg_pos], 0
.next_line:
    call read_tmp_line
    jc .done
    call uppercase_cmd_to_tok
    mov si, bat_line_buf
.sk:
    lodsb
    cmp al, ' '
    je .sk
    cmp al, '@'
    je .sk
    dec si
    test al, al
    jz .next_line
    cmp al, ';'
    je .next_line

    ; Skip REM ... and ECHO OFF
    mov di, str_rem
    call prefix_eq
    jnc .next_line
    mov di, str_echo_off
    call prefix_eq
    jnc .next_line

    ; Execute line using original case (cmd_buf)
    push word [cfg_pos]
    push word [cfg_total_len]
    call exec_command
    pop word [cfg_total_len]
    pop word [cfg_pos]
    jmp .next_line
.done:
    ret

; prefix_eq: DS:SI = text, DS:DI = NUL-terminated prefix -> CF=0 if matches
prefix_eq:
    push si
    push di
.l:
    mov ah, [di]
    test ah, ah
    jz .match
    mov al, [si]
    cmp al, ah
    jne .no
    inc si
    inc di
    jmp .l
.match:
    pop di
    pop si
    clc
    ret
.no:
    pop di
    pop si
    stc
    ret

; strip_path_prefix: DS:SI -> ASCIIZ path; returns SI past drive "X:" and last '\' or '/'
; apply_path_drive: checks CS:sfn_raw_buf for "X:" prefix.
; If present: saves cur_drive, sets cur_drive (0=A:, 1=B:), CF=1 if invalid drive (>=2).
apply_path_drive:
    push ax
    mov byte [cs:path_drv_switched], 0
    cmp byte [cs:sfn_raw_buf + 1], ':'
    jne .ok
    mov al, [cs:sfn_raw_buf]
    cmp al, 'a'
    jb .uc
    cmp al, 'z'
    ja .uc
    sub al, 32
.uc:
    sub al, 'A'
    cmp al, [cs:num_drives]
    jae .bad
    push ax
    mov al, [cs:cur_drive]
    mov [cs:path_saved_drv], al
    mov byte [cs:path_drv_switched], 1
    pop ax
    mov [cs:cur_drive], al
.ok:
    pop ax
    clc
    ret
.bad:
    pop ax
    stc
    ret

restore_path_drive:
    cmp byte [cs:path_drv_switched], 1
    jne .done
    push ax
    mov al, [cs:path_saved_drv]
    mov [cs:cur_drive], al
    mov byte [cs:path_drv_switched], 0
    pop ax
.done:
    ret

; switch_to_hdl_drv: AL = target drive (0=A:, 1=B:) for handle-based APIs
switch_to_hdl_drv:
    push ax
    mov ah, [cs:cur_drive]
    mov [cs:hdl_saved_drv], ah
    mov byte [cs:hdl_drv_switched], 0
    cmp al, ah
    je .done
    cmp byte [cs:fat_dirty_mask], 0
    jne .flush
    cmp word [cs:root_dirty_mask], 0
    jne .flush
    cmp byte [cs:hdd_fat_sec_dirty], 0
    je .no_flush
.flush:
    call flush_dirty_meta
.no_flush:
    mov [cs:cur_drive], al
    call sync_hdd_for_cur
    mov word [cs:tmp_cache_cl], 0
    mov byte [cs:hdl_drv_switched], 1
.done:
    pop ax
    ret

restore_hdl_drv:
    cmp byte [cs:hdl_drv_switched], 1
    jne .done
    push ax
    mov al, [cs:hdl_saved_drv]
    mov [cs:cur_drive], al
    call sync_hdd_for_cur
    mov word [cs:tmp_cache_cl], 0
    mov byte [cs:hdl_drv_switched], 0
    pop ax
.done:
    ret

strip_path_prefix:
    push ax
    push bx
    cmp byte [si], 0
    je .done
    cmp byte [si + 1], ':'
    jne .scan
    add si, 2
.scan:
    mov bx, si
.l:
    lodsb
    test al, al
    jz .end
    ; DBCS lead byte (CP932: 0x81..0x9F or 0xE0..0xFC): skip trail byte (0x5C safe!)
    cmp al, 0x81
    jb .not_dbcs
    cmp al, 0x9F
    jbe .skip_trail
    cmp al, 0xE0
    jb .not_dbcs
    cmp al, 0xFC
    ja .not_dbcs
.skip_trail:
    lodsb
    test al, al
    jz .end
    jmp .l
.not_dbcs:
    cmp al, '\'
    je .mark
    cmp al, '/'
    je .mark
    jmp .l
.mark:
    mov bx, si
    jmp .l
.end:
    mov si, bx
.done:
    pop bx
    pop ax
    ret

; parse_wild_pat: DS:SI -> ASCIIZ pattern -> writes 11-byte uppercase pattern with '?' wildcards to ff_pat
parse_wild_pat:
    push ax
    push bx
    push cx
    push si
    ; Fill ff_pat with spaces
    mov bx, ff_pat
    mov cx, 11
.clr:
    mov byte [bx], ' '
    inc bx
    loop .clr
    xor cx, cx
    xor ah, ah                  ; 0=base, 1=ext
.loop:
    lodsb
    test al, al
    jz .done
    cmp al, '.'
    jne .not_dot
    mov ah, 1
    xor cx, cx
    jmp .loop
.not_dot:
    cmp al, '*'
    jne .not_star
    test ah, ah
    jnz .star_ext
.sb:
    cmp cx, 8
    jae .loop
    mov bx, ff_pat
    add bx, cx
    mov byte [bx], '?'
    inc cx
    jmp .sb
.star_ext:
    cmp cx, 3
    jae .loop
    mov bx, ff_pat + 8
    add bx, cx
    mov byte [bx], '?'
    inc cx
    jmp .star_ext
.not_star:
    cmp al, 'a'
    jb .up_ok
    cmp al, 'z'
    ja .up_ok
    sub al, 32
.up_ok:
    test ah, ah
    jnz .ext_c
    cmp cx, 8
    jae .loop
    mov bx, ff_pat
    add bx, cx
    mov [bx], al
    inc cx
    jmp .loop
.ext_c:
    cmp cx, 3
    jae .loop
    mov bx, ff_pat + 8
    add bx, cx
    mov [bx], al
    inc cx
    jmp .loop
.done:
    pop si
    pop cx
    pop bx
    pop ax
    ret

; find_root_entry_attr: matches sfn_buf in root; returns CF=0, AL=attr or CF=1
find_root_entry_attr:
    push bx
    push cx
    push si
    push di
    push es
    xor bx, bx
.loop:
    xor ax, ax
    call dir_read_entry
    jc .nf
    mov al, [es:si]
    test al, al
    jz .nf
    cmp al, 0xE5
    je .next
    cmp byte [es:si + 11], 0x0F
    je .next
    push bx
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop bx
    je .found
.next:
    inc bx
    jmp .loop
.nf:
    stc
    jmp .ret
.found:
    xor ax, ax
    call dir_read_entry
    jc .nf
    mov al, [es:si + 11]
    clc
.ret:
    pop es
    pop di
    pop si
    pop cx
    pop bx
    ret

; find_next_match: scans ff_dir_cl (0=ROOT_SEG, >0=subdir chain) from ff_idx;
; writes 43-byte FindData to dta_seg:dta_off
find_next_match:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push es
.loop:
    mov bx, [ff_idx]
    inc word [ff_idx]
    mov ax, [ff_dir_cl]
    call dir_read_entry
    jc .none
    mov al, [es:si]
    test al, al
    jz .none
    cmp al, 0xE5
    je .loop
    mov al, [es:si + 11]
    cmp al, 0x0F                ; skip LFN
    je .loop
    test al, 0x08               ; skip volume label
    jnz .loop

    ; Match 11-byte name against ff_pat ('?' wildcard)
    mov cx, 11
    mov di, ff_pat
    push si
.mc:
    mov al, [di]
    cmp al, '?'
    je .m_ok
    cmp al, [es:si]
    jne .m_fail
.m_ok:
    inc di
    inc si
    loop .mc
    pop si
    jmp .matched
.m_fail:
    pop si
    jmp .loop

.matched:
    ; Copy metadata into kernel scratch then write 43B FindData to DTA
    mov al, [es:si + 11]        ; attr
    mov [ff_tmp_attr], al
    mov ax, [es:si + 22]        ; time
    mov [ff_tmp_time], ax
    mov ax, [es:si + 24]        ; date
    mov [ff_tmp_date], ax
    mov ax, [es:si + 28]        ; size lo
    mov [ff_tmp_size], ax
    mov ax, [es:si + 30]        ; size hi
    mov [ff_tmp_size + 2], ax

    ; Format 8.3 name as "NAME.EXT\0" into ff_name_buf
    mov di, ff_name_buf
    xor cx, cx
.fn_base:
    cmp cx, 8
    jae .fn_ext_chk
    push bx
    mov bx, si
    add bx, cx
    mov al, [es:bx]
    pop bx
    cmp al, ' '
    je .fn_ext_chk
    mov [di], al
    inc di
    inc cx
    jmp .fn_base
.fn_ext_chk:
    cmp byte [es:si + 8], ' '
    je .fn_nul
    mov byte [di], '.'
    inc di
    xor cx, cx
.fn_ext:
    cmp cx, 3
    jae .fn_nul
    push bx
    mov bx, si
    add bx, cx
    mov al, [es:bx + 8]
    pop bx
    cmp al, ' '
    je .fn_nul
    mov [di], al
    inc di
    inc cx
    jmp .fn_ext
.fn_nul:
    mov byte [di], 0

    ; Write per-DTA FindFirst/FindNext state (+00h..+10h) and FindData (+15h..+2Ah) to dta_seg:dta_off
    mov ax, [dta_seg]
    mov es, ax
    mov di, [dta_off]
    mov al, [ff_drive]
    mov [es:di + 0x00], al
    push di
    inc di                      ; ES:DI -> DTA+01h
    mov si, ff_pat
    mov cx, 11
    cld
    rep movsb
    pop di
    mov al, [ff_attr]
    mov [es:di + 0x0C], al
    mov ax, [ff_idx]
    mov [es:di + 0x0D], ax
    mov ax, [ff_dir_cl]
    mov [es:di + 0x0F], ax
    mov al, [ff_tmp_attr]
    mov [es:di + 0x15], al
    mov ax, [ff_tmp_time]
    mov [es:di + 0x16], ax
    mov ax, [ff_tmp_date]
    mov [es:di + 0x18], ax
    mov ax, [ff_tmp_size]
    mov [es:di + 0x1A], ax
    mov ax, [ff_tmp_size + 2]
    mov [es:di + 0x1C], ax
    mov si, ff_name_buf
    add di, 0x1E
    mov cx, 13
.cp_name:
    lodsb
    stosb
    test al, al
    jz .ok
    loop .cp_name
.ok:
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    clc
    ret
.none:
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    stc
    ret

; lfn_find_next_match: scans ROOT_SEG from lfn_ff_idx, verifies VFAT LFN entries,
; writes WIN32_FIND_DATA (318B) to lfn_fd_seg:lfn_fd_off.
lfn_find_next_match:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push es
.loop:
    mov bx, [lfn_ff_idx]
    xor ax, ax
    call dir_read_entry         ; ES:SI -> 32-byte dir entry (0..disk_root_entries-1)
    jc .none
    inc word [lfn_ff_idx]
    mov al, [es:si]
    test al, al
    jz .none
    cmp al, 0xE5
    je .reset_loop
    mov al, [es:si + 11]
    cmp al, 0x0F                ; LFN entry
    je .handle_lfn
    test al, 0x08               ; volume label
    jnz .reset_loop

    ; Normal SFN entry: match against ff_pat OR valid LFN exists
    mov byte [lfn_tmp_ok], 0
    cmp byte [lfn_active], 0
    je .chk_pat
    cmp byte [lfn_expect_seq], 0
    jne .chk_pat
    push bx
    mov bx, si
    call calc_sfn_checksum_es_bx
    pop bx
    cmp al, [lfn_csum]
    jne .chk_pat
    mov byte [lfn_tmp_ok], 1

.chk_pat:
    ; For "*.*" (all '?'), always match; otherwise match SFN
    mov cx, 11
    mov di, ff_pat
    push si
.mc:
    mov al, [di]
    cmp al, '?'
    je .m_ok
    cmp al, [es:si]
    jne .m_fail
.m_ok:
    inc di
    inc si
    loop .mc
    pop si
    jmp .matched
.m_fail:
    pop si
    mov byte [lfn_active], 0
    jmp .loop

.handle_lfn:
    push bx
    mov bx, si
    call parse_lfn_entry_es_bx
    pop bx
    jmp .loop

.reset_loop:
    mov byte [lfn_active], 0
    jmp .loop

.matched:
    ; Copy metadata
    mov al, [es:si + 11]
    mov [ff_tmp_attr], al
    mov ax, [es:si + 22]
    mov [ff_tmp_time], ax
    mov ax, [es:si + 24]
    mov [ff_tmp_date], ax
    mov ax, [es:si + 28]
    mov [ff_tmp_size], ax
    mov ax, [es:si + 30]
    mov [ff_tmp_size + 2], ax

    ; Format SFN "NAME.EXT\0" into ff_name_buf
    mov di, ff_name_buf
    xor cx, cx
.fb:
    cmp cx, 8
    jae .fec
    push bx
    mov bx, si
    add bx, cx
    mov al, [es:bx]
    pop bx
    cmp al, ' '
    je .fec
    mov [di], al
    inc di
    inc cx
    jmp .fb
.fec:
    cmp byte [es:si + 8], ' '
    je .fnul
    mov byte [di], '.'
    inc di
    xor cx, cx
.fe:
    cmp cx, 3
    jae .fnul
    push bx
    mov bx, si
    add bx, cx
    mov al, [es:bx + 8]
    pop bx
    cmp al, ' '
    je .fnul
    mov [di], al
    inc di
    inc cx
    jmp .fe
.fnul:
    mov byte [di], 0

    ; Zero caller 318-byte WIN32_FIND_DATA at lfn_fd_seg:lfn_fd_off
    mov ax, [lfn_fd_seg]
    mov es, ax
    mov di, [lfn_fd_off]
    push di
    mov cx, 159
    xor ax, ax
    rep stosw
    pop di

    xor ah, ah
    mov al, [ff_tmp_attr]
    mov [es:di + 0x00], ax
    mov ax, [ff_tmp_time]
    mov [es:di + 0x14], ax
    mov ax, [ff_tmp_date]
    mov [es:di + 0x16], ax
    mov ax, [ff_tmp_size]
    mov [es:di + 0x20], ax
    mov ax, [ff_tmp_size + 2]
    mov [es:di + 0x22], ax

    ; cFileName (+0x2C): use lfn_buf if valid LFN, else ff_name_buf
    push di
    add di, 0x2C
    cmp byte [lfn_tmp_ok], 0
    je .use_sfn
    mov si, lfn_buf
    jmp .cp_long
.use_sfn:
    mov si, ff_name_buf
.cp_long:
    mov cx, 260
.cpl:
    lodsb
    stosb
    test al, al
    jz .cpl_done
    loop .cpl
.cpl_done:
    pop di

    ; cAlternateFileName (+0x130): ff_name_buf
    add di, 0x130
    mov si, ff_name_buf
    mov cx, 14
.cps:
    lodsb
    stosb
    test al, al
    jz .cps_done
    loop .cps
.cps_done:
    mov byte [lfn_active], 0
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    clc
    ret

.none:
    mov byte [lfn_active], 0
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    stc
    ret

boot_dev:    db 0
media_id_byte: db 0xFE
media_id_hdd:  db 0xF8
lfn_fsname:  db "FAT12", 0
lfn_sh_open: db 0
lfn_tmp_ok:  db 0
lfn_ff_idx:  dw 0
lfn_ff_drive: db 0
lfn_fd_off:  dw 0
lfn_fd_seg:  dw 0
verify_flag: db 0
break_flag:  db 0
cur_psp:     dw PSP_SEG
cur_base_psp: dw PSP_SEG
fn43_op:      db 0
fn43_new_attr: db 0
tmp_seq:      db 0
alloc_strat: dw 0
last_err_ax: dw 0
dta_off:     dw 0x0080
dta_seg:     dw PSP_SEG
ff_idx:      dw 0
ff_drive:    db 0
ff_attr:     dw 0
ff_pat:      times 11 db ' '
ff_tmp_attr: db 0
ff_tmp_time: dw 0
ff_tmp_date: dw 0
ff_tmp_size: dd 0
ff_name_buf: times 16 db 0
mcb_next_seg:  dw PSP_SEG + 0x1000 ; right above PSP_SEG + 64 KiB
mcb_limit_seg: dw 0x9800        ; right below FAT_SEG (9800h)
mcb_alloc_tab: times (16 * 5) db 0 ; 16 slots: seg(2), paras(2), state(1: 0=empty,1=used,2=freed)
cfg_xms:     db 1
cfg_ems:       db 1
cfg_mouse:     db 1
cfg_files:   db 20
cfg_buffers: db 20
cfg_pos:     dw 0
cfg_total_len: dw 0
fname_config_sys: db "CONFIG.SYS", 0
fname_autoexec:   db "AUTOEXEC.BAT", 0
str_xms_off: db "XMS=OFF", 0
str_xms_on:  db "XMS=ON", 0
str_ems_off: db "EMS=OFF", 0
str_ems_on:    db "EMS=ON", 0
str_mouse_off: db "MOUSE=OFF", 0
str_mouse_on:  db "MOUSE=ON", 0
str_shell_cmd: db "SHELL=COMMAND.COM", 0
fname_command_com: db "COMMAND", 0
cfg_shell_com: db 0
str_device:    db "DEVICE", 0
str_devicehigh: db "DEVICEHIGH", 0
str_con_name:  db "CON     "
DEV_MAX_COUNT  equ 4
DEV_STRIDE     equ 80
cfg_dev_count: db 0
cfg_dev_high:  times DEV_MAX_COUNT db 0
cfg_dev_high_tmp: db 0
dev_cur_high:  db 0
dev_in_umb:    db 0
umb_cur_seg:   dw 0
umb_end_seg:   dw 0
dev_saved_umb: dw 0
; Reuse hist_buf (640B, unused during CONFIG.SYS boot) for one-shot DEVICE= queue
; to keep resident kernel under 32KB (TOP mode 9000:0010..9800:0000).
cfg_dev_list   equ hist_buf
dev_path_buf   equ (hist_buf + 320)
dev_args_buf   equ (hist_buf + 384)
dev_req_hdr    equ (hist_buf + 450)
dev_strat_ptr: dw 0, 0
dev_intr_ptr:  dw 0, 0
dev_load_seg:  dw 0
dev_saved_mcb_limit: dw 0
dev_file_hdl:  dw 0
dev_size_lo:   dw 0
dev_size_hi:   dw 0
dev_read_seg:  dw 0
dev_read_rem_lo: dw 0
dev_read_rem_hi: dw 0
str_rem:     db "REM", 0
str_files:   db "FILES", 0
str_buffers: db "BUFFERS", 0
str_echo_off: db "ECHO OFF", 0
bat_line_buf: times CMD_MAX db 0
hma_mode:    db 0
kern_ss:     dw 0x9B00
tn_src_buf equ lfn_in_buf       ; share 260B LFN buffer (AH=60h never calls AH=71h)
tn_seg_buf: times 64 db 0
cur_drive:   db 0
net_machine_name: db "M26DOS         ", 0
con_dev_info: db 0x83
redir_hdl_1: dw 0xFFFF
redir_hdl_2: dw 0xFFFF
stdout_ch_buf: db 0
indos_flag:  db 0
lock_tab:    times (16 * 7) db 0 ; handle(2), off_lo(2), len_lo(2), used(1)
cur_cp:     dw 932
ext_cntry_cp: dw 0
ext_cntry_buf:
    db 1                        ; +0: info ID (01h = general)
    dw 38                       ; +1: length following
    dw 81                       ; +3: country code (Japan)
ext_cntry_cp_val:
    dw 932                      ; +5: active code page
country_info_jp:
    dw 2                        ; +0x00: date format (YY/MM/DD)
    db '\', 0, 0, 0, 0          ; +0x02: currency symbol
    db ',', 0                   ; +0x07: thousands separator
    db '.', 0                   ; +0x09: decimal separator
    db '/', 0                   ; +0x0B: date separator
    db ':', 0                   ; +0x0D: time separator
    db 0                        ; +0x0F: currency format
    db 0                        ; +0x10: currency decimal places
    db 1                        ; +0x11: time format (24-hour)
    dd 0                        ; +0x12: case-map routine ptr
    db ',', 0                   ; +0x16: data list separator
    times 10 db 0               ; +0x18..+0x21: reserved (total 34 bytes)
sw_date_set: db 0
sw_year:     dw 0
sw_month:    db 0
sw_day:      db 0
sw_time_set: db 0
sw_hour:     db 0
sw_min:      db 0
sw_sec:      db 0
sw_hsec:     db 0
dpb_a:
    db 0, 0                     ; +00 drive, +01 unit
    dw 1024                     ; +02 bytes per sector
    db 0, 0                     ; +04 spc-1, +05 shift
    dw 1                        ; +06 reserved sectors
    db 2                        ; +08 nfats
    dw 192                      ; +09 root entries
    dw 11                       ; +0B first data sector
    dw 1222                     ; +0D max cluster
    db 2                        ; +0F sectors per FAT
    dw 5                        ; +10 first root sector
    dd 0                        ; +12 device driver ptr
    db 0                        ; +16 reserved
    db 0xFE                     ; +17 media ID
    db 0                        ; +18 access flag
    dw 0xFFFF, 0xFFFF           ; +19 next DPB
    times 4 db 0                ; +1D..+20 (total 33B)
dpb_b:
    db 1, 1                     ; +00 drive, +01 unit
    dw 1024                     ; +02 bytes per sector
    db 0, 0                     ; +04 spc-1, +05 shift
    dw 1                        ; +06 reserved sectors
    db 2                        ; +08 nfats
    dw 192                      ; +09 root entries
    dw 11                       ; +0B first data sector
    dw 1222                     ; +0D max cluster
    db 2                        ; +0F sectors per FAT
    dw 5                        ; +10 first root sector
    dd 0                        ; +12 device driver ptr
    db 0                        ; +16 reserved
    db 0xFE                     ; +17 media ID
    db 0                        ; +18 access flag
    dw 0xFFFF, 0xFFFF           ; +19 next DPB
    times 4 db 0                ; +1D..+20 (total 33B)
sysvars_mcb_ptr: dw PSP_SEG - 2 ; [ES:BX - 2] = first MCB segment (DOS 'M' sentinel before PSP_SEG-1)
sysvars_tbl:
    times 0x20 db 0             ; +0x00..+0x1F (DPB/SFT/CDS pointers reserved)
    db 2                        ; +0x20: number of block devices (A:/B:)
    db 2                        ; +0x21: LASTDRIVE
    ; +0x22: NUL device header (18 bytes)
    dw 0xFFFF, 0xFFFF           ; next device pointer
    dw 0x8004                   ; attributes (char device | NUL)
    dw 0x0000                   ; strategy offset
    dw 0x0000                   ; interrupt offset
    db "NUL     "               ; 8-byte device name
clk_dev_hdr:
    dw 0xFFFF, 0xFFFF           ; next -> blk_dev_hdr (wired at boot)
    dw 0x8008                   ; char device | CLOCK$
    dw blk_strategy             ; share request-header save stub
    dw clk_interrupt
    db "CLOCK$  "
clk_interrupt:
    push bx
    push es
    les bx, [cs:blk_req_off]
    mov word [es:bx + 3], 0x0100 ; DONE
    pop es
    pop bx
    retf
blk_dev_hdr:
    dw 0xFFFF, 0xFFFF           ; next device pointer
    dw 0x0800                   ; block device (open/close/removable)
    dw blk_strategy
    dw blk_interrupt
    db 2, 0, 0, 0, 0, 0, 0, 0   ; 2 units (A:/B:)
blk_req_off: dw 0
blk_req_seg: dw 0
blk_bpb_fdd:
    dw 1024                     ; +00 bytes/sec
    db 1                        ; +02 spc
    dw 1                        ; +03 reserved
    db 2                        ; +05 nfats
    dw 192                      ; +06 root entries
    dw 1232                     ; +08 total sectors
    db 0xFE                     ; +0A media
    dw 2                        ; +0B sectors/FAT
blk_bpb_hdd:
    dw 512                      ; +00 bytes/sec
    db 1                        ; +02 spc
    dw 1                        ; +03 reserved
    db 2                        ; +05 nfats
    dw 512                      ; +06 root entries
    dw 0xFFFF                   ; +08 total sectors
    db 0xF8                     ; +0A media
    dw 1                        ; +0B sectors/FAT
blk_strategy:
    mov [cs:blk_req_off], bx
    mov [cs:blk_req_seg], es
    retf
blk_interrupt:
    push ax
    push bx
    push cx
    push dx
    push si
    push ds
    push es
    les bx, [cs:blk_req_off]
    mov al, [es:bx + 2]
    cmp al, 1                   ; MEDIA CHECK
    je .blk_media
    cmp al, 2                   ; BUILD BPB
    je .blk_bpb
    cmp al, 4                   ; INPUT (READ)
    je .blk_read
    cmp al, 8                   ; OUTPUT (WRITE)
    je .blk_write
    cmp al, 9                   ; OUTPUT WITH VERIFY
    je .blk_write
    jmp .blk_done
.blk_media:
    mov word [es:bx + 0x0E], 1  ; media not changed (clear hi byte for word checks)
    jmp .blk_done
.blk_bpb:
    push cs
    pop ds
    mov si, hdd_state_0
    cmp byte [es:bx + 1], 0
    je .blk_bpb_chk
    mov si, hdd_state_1
.blk_bpb_chk:
    cmp byte [si], 0
    jne .blk_bpb_is_hdd
    mov word [es:bx + 0x12], blk_bpb_fdd
    mov [es:bx + 0x14], cs
    jmp .blk_done
.blk_bpb_is_hdd:
    mov al, [si + 1]
    mov [blk_bpb_hdd + 2], al
    mov ax, [si + 6]
    mov [blk_bpb_hdd + 3], ax
    mov ax, [si + 20]           ; unclamped BPB disk_root_entries (e.g. 512)
    mov [blk_bpb_hdd + 6], ax
    mov ax, [si + 10]
    mov [blk_bpb_hdd + 11], ax
    mov word [es:bx + 0x12], blk_bpb_hdd
    mov [es:bx + 0x14], cs
    jmp .blk_done
.blk_read:
    mov al, [es:bx + 1]         ; unit (0=A:, 1=B:)
    mov cx, [es:bx + 0x12]      ; sector count
    mov dx, [es:bx + 0x14]      ; start sector
    lds bx, [es:bx + 0x0E]      ; transfer address DS:BX
    int 0x25
    jmp .blk_io_after
.blk_write:
    mov al, [es:bx + 1]         ; unit (0=A:, 1=B:)
    mov cx, [es:bx + 0x12]      ; sector count
    mov dx, [es:bx + 0x14]      ; start sector
    lds bx, [es:bx + 0x0E]      ; transfer address DS:BX
    int 0x26
.blk_io_after:
    jc .blk_io_err
    add sp, 2                   ; discard saved FLAGS from INT 25h/26h
    les bx, [cs:blk_req_off]
    jmp .blk_done
.blk_io_err:
    add sp, 2
    les bx, [cs:blk_req_off]
    mov word [es:bx + 0x12], 0  ; 0 sectors transferred
    mov word [es:bx + 3], 0x810C ; ERROR | DONE | general failure
    jmp .blk_ret
.blk_done:
    mov word [es:bx + 3], 0x0100 ; DONE
.blk_ret:
    pop es
    pop ds
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    retf
hdl_saved_drv:    db 0
hdl_drv_switched: db 0
flush_err:        db 0
dir_saved_drv: db 0
path_saved_drv: db 0
path_drv_switched: db 0
kbd_seq_pos: db 0
kbd_seq_len: db 0
kbd_seq_buf: times 16 db 0
; PC-98 INT DCh 546-byte extended function/editing key table (SPEC-0029):
;   0..239   : F1..F15 (15 x 16B)
;   240..479 : Shift+F1..F15 (15 x 16B)
;   480..545 : ROLL UP, ROLL DN, INS, DEL, UP, LEFT, RIGHT, DOWN, HOME, HELP, SH+HOME (11 x 6B)
last_fk_shift: db 0
fnkey_tbl:
    times 480 db 0
    db 0,0,0,0,0,0              ; E0 ROLL UP (36h)
    db 0,0,0,0,0,0              ; E1 ROLL DN (37h)
    db 0,0,0,0,0,0              ; E2 INS     (38h)
    db 0x7F,0,0,0,0,0           ; E3 DEL     (39h)
    db 0x0B,0,0,0,0,0           ; E4 UP      (3Ah)
    db 0x08,0,0,0,0,0           ; E5 LEFT    (3Bh)
    db 0x0C,0,0,0,0,0           ; E6 RIGHT   (3Ch)
    db 0x0A,0,0,0,0,0           ; E7 DOWN    (3Dh)
    db 0x1A,0,0,0,0,0           ; E8 HOME    (3Eh)
    db 0,0,0,0,0,0              ; E9 HELP    (3Fh)
    db 0x1A,0,0,0,0,0           ; E10 SH+HOME(AEh)
exec_depth:      db 0
exec_child_psp:  dw 0
exec_parent_psp: dw 0
exec_parent_mcb: dw 0
exec_parent_ss:  dw 0
exec_parent_sp:  dw 0
exec_parent_redir1: dw 0xFFFF
exec_parent_redir2: dw 0xFFFF
exec_parent_dta_seg: dw PSP_SEG
exec_parent_dta_off: dw 0x0080
exec_term_off:   dw 0
exec_term_seg:   dw 0
exec_parent_mcb_tab: times (16 * 5) db 0
exec_cmd_off:    dw 0
exec_cmd_seg:    dw 0
last_rc:     db 0
cur_row:     db 0
cur_col:     db 0
hist_count:  db 0
hist_view:   db 0
rsearch_active: db 0
rsearch_pat: times 32 db 0
arg_ptr:     dw 0

dbcs_table:  db 0x81, 0x9F, 0xE0, 0xFC, 0x00, 0x00

cmd_ver:     db "VER", 0
cmd_cls:     db "CLS", 0
cmd_echo:    db "ECHO", 0
cmd_dir:     db "DIR", 0
cmd_cd:      db "CD", 0
cmd_chdir:   db "CHDIR", 0
cmd_type:    db "TYPE", 0
cmd_help:    db "HELP", 0
cmd_path:    db "PATH", 0
cmd_md:      db "MD", 0
cmd_mkdir:   db "MKDIR", 0
cmd_rd:      db "RD", 0
cmd_rmdir:   db "RMDIR", 0
cmd_del:     db "DEL", 0
cmd_erase:   db "ERASE", 0
cmd_ren:     db "REN", 0
cmd_rename:  db "RENAME", 0
cmd_copy:    db "COPY", 0
msg_dir_err: db "Unable to create directory", 0x0D, 0x0A, "$"
msg_cmd_fail: db "Command failed", 0x0D, 0x0A, "$"
msg_copied:  db "        1 file(s) copied", 0x0D, 0x0A, "$"
cp_in_hdl:   dw 0
cp_out_hdl:  dw 0
copy_src_buf equ lfn_buf        ; share 261B LFN buffer (shell COPY/REN use SFN only)
copy_dst_buf equ (lfn_buf + 64)
copy_io_buf  equ lfn_in_buf     ; share 260B LFN buffer (shell COPY uses SFN 3Dh/3Fh/40h)
msg_no_path: db "No Path", 0x0D, 0x0A, "$"
msg_path_eq: db "PATH=$"
path_env:    times 128 db 0
path_orig_tok: times 16 db 0
ext_com:     db "COM", 0
ext_exe:     db "EXE", 0
ext_empty:   db 0
sjis_lead:   db 0
esc_state:   db 0
esc_row:     db 0
esc_csi_priv: db 0
esc_csi_p1:  db 0
esc_csi_p2:  db 0
esc_csi_idx: db 0
exe_ss:      dw 0
exe_sp:      dw 0
exe_ip:      dw 0
exe_cs:      dw 0
exe_img_seg: dw 0
lfn_slot_offs: db 1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30
lfn_active:  db 0
lfn_csum:    db 0
lfn_expect_seq: db 0
file_rem:    dw 0
type_rem_hi: dw 0
exec_seg:    dw 0

%ifdef USE_VERSION_INC
%include "build/version.inc"
%endif
%ifndef M26DOS_VER
%define M26DOS_VER "0.1.3"
%endif
msg_banner:  db "m26dos ", M26DOS_VER, " - clean-room PC-98 DOS", 0x0D, 0x0A, '$'
msg_hma:     db "Kernel: HMA (FFFF:0010)", '$'
msg_top:     db "Kernel: TOP (9000:0010)", '$'
msg_free_pre: db " | Free conv: ", '$'
msg_free_suf: db " KB", 0x0D, 0x0A, '$'
msg_prompt:  db "A:\>", '$'
msg_ver:     db "m26dos ", M26DOS_VER, " (MS-DOS 3.30 compatible core)", 0x0D, 0x0A, '$'
msg_dir_hdr: db "Directory of A:\", 0x0D, 0x0A, '$'
msg_dir_hdr_np: db "Directory of ", '$'
msg_dir_files:  db " file(s) ", '$'
msg_dir_bytes:  db " bytes", 0x0D, 0x0A, '$'
msg_dir_free:   db " bytes free", 0x0D, 0x0A, '$'
msg_dir_pause:  db "Press any key to continue . . .", '$'
dir_file_cnt:   dw 0
dir_total_lo:   dw 0
dir_total_hi:   dw 0
msg_dir_tag: db "<DIR>", '$'
msg_inv_dir: db "Invalid directory", 0x0D, 0x0A, '$'
msg_bad_drive: db "Invalid drive specification", 0x0D, 0x0A, '$'
msg_help:    db "Commands: VER, DIR, CD, MD, RD, DEL, REN, COPY, TYPE, ECHO, CLS, HELP", 0x0D, 0x0A, '$'
msg_bad_cmd: db "Bad command or file name", 0x0D, 0x0A, '$'
msg_not_found: db "File not found", 0x0D, 0x0A, '$'
msg_disk_err: db "Disk read error", 0x0D, 0x0A, '$'

; try_tab_complete: BX = current cmd_buf len; appends first matching suffix.
; Supports current subdirectory and optional path prefix (e.g. VZ\T -> VZ\TOOL).
; Directories append trailing '\'.
try_tab_complete:
    push ax
    push cx
    push dx
    push si
    push di
    push es

    ; Find token start (after last space)
    mov si, bx
.find_sp:
    test si, si
    jz .sp_done
    cmp byte [cmd_buf + si - 1], ' '
    je .sp_done
    dec si
    jmp .find_sp
.sp_done:
    cmp si, bx
    je .done

    ; Check if token contains '\' or '/'
    mov di, si
    xor dx, dx                  ; DX = 0 if no slash, else index+1 after last slash
.find_sl:
    cmp di, bx
    jae .sl_done
    mov al, [cmd_buf + di]
    cmp al, '\'
    je .mark_sl
    cmp al, '/'
    je .mark_sl
    inc di
    jmp .find_sl
.mark_sl:
    inc di
    mov dx, di
    jmp .find_sl
.sl_done:
    test dx, dx
    jnz .with_path

    ; No slash: search current working directory
    push cx
    call load_fat_and_root
    pop cx
    jc .done
    call get_cwd_cl_ax
    mov [tab_dir_cl], ax
    jmp .have_dir

.with_path:
    ; Copy token[si..bx) to sfn_raw_buf (NUL-terminated) and resolve parent dir
    push bx
    push si
    push dx
    mov di, sfn_raw_buf
    mov cx, bx
    sub cx, si
    cmp cx, 63
    jbe .tp_ok
    mov cx, 63
.tp_ok:
.tp_cp:
    mov al, [cmd_buf + si]
    mov [di], al
    inc si
    inc di
    loop .tp_cp
    mov byte [di], 0
    call load_fat_and_root
    jc .tp_fail
    call resolve_sfn_parent_dir
    jc .tp_fail
    mov ax, [cur_op_dir_cl]
    mov [tab_dir_cl], ax
    pop dx
    pop si
    pop bx
    mov si, dx                  ; prefix starts right after last slash
    jmp .have_dir
.tp_fail:
    pop dx
    pop si
    pop bx
    jmp .done

.have_dir:
    mov cx, bx
    sub cx, si                  ; prefix length
    cmp cx, 8
    ja .done

    ; Copy uppercased prefix to tab_pfx
    mov di, tab_pfx
    push cx
    test cx, cx
    jz .pfx_done
.cp_pfx:
    mov al, [cmd_buf + si]
    cmp al, 'a'
    jb .u_ok
    cmp al, 'z'
    ja .u_ok
    sub al, 32
.u_ok:
    stosb
    inc si
    loop .cp_pfx
.pfx_done:
    mov byte [di], 0
    pop cx                      ; CX = prefix len

    ; Scan directory entries via dir_read_entry (works for root and subdirs)
    xor dx, dx                  ; DX = entry index
.dir_loop:
    push bx
    mov ax, [tab_dir_cl]
    mov bx, dx
    call dir_read_entry
    pop bx
    jc .done
    mov al, [es:si]
    test al, al
    jz .done
    cmp al, 0xE5
    je .dir_next
    cmp al, '.'                 ; skip "." and ".."
    je .dir_next
    mov al, [es:si + 11]
    cmp al, 0x0F                ; skip LFN entries
    je .dir_next
    test al, 0x08               ; skip volume labels
    jnz .dir_next

    ; Compare prefix against ES:SI[0..CX-1]
    test cx, cx
    jz .matched
    push cx
    push si
    mov di, tab_pfx
.cmp:
    mov al, [es:si]
    cmp al, [di]
    jne .cmp_fail
    inc si
    inc di
    loop .cmp
    pop si
    pop cx
.matched:
    ; Match! Append remaining non-space base chars (up to 8)
    mov di, cx
.app:
    cmp di, 8
    jae .app_end
    push bx
    mov bx, si
    add bx, di
    mov al, [es:bx]
    pop bx
    cmp al, ' '
    je .app_end
    cmp bx, CMD_MAX - 1
    jae .done
    mov [cmd_buf + bx], al
    inc bx
    call con_putc
    inc di
    jmp .app
.app_end:
    ; Append trailing '\' for directories
    test byte [es:si + 11], 0x10
    jz .done
    cmp bx, CMD_MAX - 1
    jae .done
    mov al, '\'
    mov [cmd_buf + bx], al
    inc bx
    call con_putc
    jmp .done
.cmp_fail:
    pop si
    pop cx
.dir_next:
    inc dx
    jmp .dir_loop

.done:
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop ax
    ret

tab_dir_cl:  dw 0

sfn_raw_buf: times 64 db 0
new_raw_buf: times 64 db 0
wr_attr:     db 0
tab_pfx:     times 12 db 0
read_total:  dw 0
tmp_cache_cl: dw 0
fat_root_cached_drv: db 0xFF
fat_dirty_mask:     db 0
root_dirty_mask:    dw 0
last_found_dir_idx: dw 0xFFFF
lfn_in_buf:         times 260 db 0
lfn_in_len:         dw 0
lfn_action:         dw 0
lfn_attr:           db 0
lfn_wr_csum:        db 0
lfn_have_buf:       db 0
lfn_n_ent:          dw 0
lfn_base_slot:      dw 0
lfn_start_idx:      dw 0xFFFF
disk_is_hdd:    db 0
hdd_drv_num:    db 0
num_drives:     db 2
hdd_unit:       db 0
hdd2_present:   db 0
disk_is_fat16:  db 0
disk_spc:       db 1
disk_part_lo:   dw 0
disk_part_hi:   dw 0
disk_fat_lba:   dw 1
disk_fat2_lba:  dw 3
disk_fat_secs:  dw 2
disk_root_lba:  dw 5
disk_root_secs: dw 6
disk_data_lba:      dw 11
disk_max_cl:        dw 1223
disk_root_entries:  dw 192
hdd_state_0:        times 22 db 0
hdd_state_1:        times 22 db 0
hdd_fat_cached_sec: dw 0xFFFF
hdd_fat_sec_dirty:  db 0
fdd_daua:           db 0x90
fdd_n:              db 3
fdd_bps:            dw 1024
fdd_bps_shift:      db 10
fdd_para_shift:     db 6
fdd_ent_shift:      db 5
fdd_spt:            dw 8
fdd_heads:          dw 2
fdd_spc:            db 1
fdd_fat_lba:        dw 1
fdd_fat2_lba:       dw 3
fdd_fat_secs:       dw 2
fdd_root_lba:       dw 5
fdd_root_secs:      dw 6
fdd_data_lba:       dw 11
fdd_root_entries:   dw 192
fdd_max_cl:         dw 1223
fdd_media:          db 0xFE
fdd_fat_cached:     dw 0xFFFF
fdd_fat_dirty:      db 0
ftab:        times FTAB_BYTES db 0 ; FTAB_SLOTS * 12 bytes

cmd_buf:     times CMD_MAX db 0
tok_buf:     times 64 db 0
sfn_buf:     times 11 db 0
lfn_buf:     times 261 db 0
hist_buf:    times HIST_COUNT * HIST_STRIDE db 0

; ============================================================================
; Subdirectory / CWD helpers (SPEC-0036)
; ============================================================================

print_prompt:
    push ax
    push si
    mov al, [cur_drive]
    add al, 'A'
    call con_putc
    mov al, ':'
    call con_putc
    mov al, '\'
    call con_putc
    call get_cwd_path_si
    call print_asciiz
    mov al, '>'
    call con_putc
    pop si
    pop ax
    ret

get_cwd_cl_ax:
    push bx
    xor bh, bh
    mov bl, [cur_drive]
    shl bx, 1
    mov ax, [cwd_clusters + bx]
    pop bx
    ret

get_cwd_path_si:
    push ax
    push cx
    xor ah, ah
    mov al, [cur_drive]
    mov cl, 6
    shl ax, cl
    mov si, cwd_paths
    add si, ax
    pop cx
    pop ax
    ret

; dir_read_entry: AX = dir_cluster (0=root), BX = entry index (0..)
; Assumes DS=CS and FAT/root already loaded. Returns CF=0, ES:SI -> 32B entry.
; get_cur_root_entries: returns AX = fdd_root_entries (FDD) or disk_root_entries (HDD)
get_cur_root_entries:
    call is_cur_hdd
    je .hdd
    mov ax, [cs:fdd_root_entries]
    test ax, ax
    jnz .ok
    mov ax, 192
    ret
.hdd:
    mov ax, [cs:disk_root_entries]
    test ax, ax
    jnz .ok
    mov ax, 192
.ok:
    ret

; mark_or_flush_root_idx: AX = root slot index; marks ROOT_SEG dirty (0..191) or flushes TMP_SEG (192..)
mark_or_flush_root_idx:
    cmp ax, 192
    jae .ext
    call mark_root_dirty_idx
    ret
.ext:
    call dir_flush_last_sub
    ret

dir_read_entry:
    push ax
    push bx
    push cx
    push dx
    push di

    test ax, ax
    jnz .sub
    ; Root directory: 0..191 in ROOT_SEG, 192..disk_root_entries-1 streamed via TMP_SEG (512B/sec)
    call get_cur_root_entries
    cmp bx, ax
    jae .fail
    cmp bx, 192
    jae .root_ext
    mov si, bx
    mov cl, 5
    shl si, cl
    mov dx, ROOT_SEG
    mov es, dx
    clc
    jmp .out
.root_ext:
    mov ax, bx
    mov cl, 4
    shr ax, cl                  ; sec_idx = bx / 16 (512B/sec)
    and bx, 0x000F              ; ent_in_sec = bx % 16
    call is_cur_hdd
    je .re_hdd
    add ax, [cs:fdd_root_lba]
    jmp .re_go
.re_hdd:
    add ax, [cs:disk_root_lba]
.re_go:
    mov [cs:dir_last_lba], ax
    push bx
    mov cx, 1
    mov dx, TMP_SEG
    call fd_read_sectors
    pop bx
    jc .fail
    mov word [cs:tmp_cache_cl], 0
    mov si, bx
    mov cl, 5
    shl si, cl
    mov dx, TMP_SEG
    mov es, dx
    clc
    jmp .out

.sub:
    ; Subdirectory cluster chain (1 sector at a time in TMP_SEG)
    push ax                     ; save start cluster
    call is_cur_hdd
    je .sub_hdd
    mov cx, 1
    push ax
    mov ax, cx
    mov cl, [cs:fdd_ent_shift]  ; 5 (32 entries/1024B) or 4 (16 entries/512B)
    shl ax, cl
    mov cx, ax
    pop ax
    xor dx, dx
    mov dl, [cs:fdd_spc]
    mov di, dx
    jmp .sub_calc
.sub_hdd:
    mov cx, 16                  ; entries_per_sec (512B)
    xor dx, dx
    mov dl, [disk_spc]
    mov di, dx
.sub_calc:
    ; sec_idx = BX / entries_per_sec, ent_in_sec = BX % entries_per_sec
    mov ax, bx
    xor dx, dx
    div cx                      ; AX = sec_idx, DX = ent_in_sec
    push dx                     ; save ent_in_sec
    ; cl_hop = sec_idx / spc, sec_in_cl = sec_idx % spc
    xor dx, dx
    div di                      ; AX = cl_hop, DX = sec_in_cl
    mov cx, ax                  ; CX = cl_hop
    mov bx, dx                  ; BX = sec_in_cl
    pop di                      ; DI = ent_in_sec
    pop ax                      ; AX = start cluster

.hop:
    test cx, cx
    jz .hop_done
    call next_fat12_cluster
    cmp ax, 2
    jb .fail
    call is_eoc_cluster
    jc .fail
    dec cx
    jmp .hop
.hop_done:
    cmp ax, 2
    jb .fail
    call is_eoc_cluster
    jc .fail
    push di                     ; save ent_in_sec
    call cl_to_lba_cx           ; AX = cluster start LBA
    add ax, bx                  ; + sec_in_cl
    mov [cs:dir_last_lba], ax
    mov cx, 1
    mov dx, TMP_SEG
    call fd_read_sectors
    pop di
    jc .fail
    mov word [cs:tmp_cache_cl], 0
    mov si, di
    mov cl, 5
    shl si, cl
    mov dx, TMP_SEG
    mov es, dx
    clc
    jmp .out
.fail:
    stc
.out:
    pop di
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; dir_find_subdir_cl: AX = parent cluster (0=root), CS:sfn_buf = 11B 8.3 name
; Returns CF=0, AX = child first cluster (attr & 0x10), else CF=1.
dir_find_subdir_cl:
    push bx
    push cx
    push dx
    push si
    push di
    push es

    mov dx, ax                  ; DX = parent cluster
    xor bx, bx                  ; entry index
.l:
    mov ax, dx
    call dir_read_entry
    jc .nf
    mov al, [es:si]
    test al, al
    jz .nf
    cmp al, 0xE5
    je .nxt
    mov al, [es:si + 11]
    cmp al, 0x0F
    je .nxt
    test al, 0x08
    jnz .nxt
    test al, 0x10               ; must be directory
    jz .nxt
    push si
    push di
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop di
    pop si
    jne .nxt
    mov ax, [es:si + 26]        ; first cluster
    clc
    jmp .out
.nxt:
    inc bx
    jmp .l
.nf:
    stc
.out:
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    ret

; cwd_path_append: appends CS:seg_buf to CS:tmp_dir_path with '\' separator
cwd_path_append:
    push ax
    push cx
    push si
    push di
    mov di, tmp_dir_path
    xor cx, cx
.find_end:
    cmp byte [di], 0
    je .at_end
    inc di
    inc cx
    cmp cx, 62
    jae .done
    jmp .find_end
.at_end:
    test cx, cx
    jz .copy
    mov byte [di], '\'
    inc di
    inc cx
    cmp cx, 62
    jae .done
.copy:
    mov si, seg_buf
.cp:
    lodsb
    test al, al
    jz .term
    cmp cx, 62
    jae .term
    stosb
    inc cx
    jmp .cp
.term:
    mov byte [di], 0
.done:
    pop di
    pop si
    pop cx
    pop ax
    ret

; cwd_path_pop: removes last '\segment' from CS:tmp_dir_path
cwd_path_pop:
    push ax
    push bx
    push si
    mov si, tmp_dir_path
    xor bx, bx                  ; last '\' + 1 or 0
.scan:
    lodsb
    test al, al
    jz .done_scan
    cmp al, 0x81
    jb .not_dbcs
    cmp al, 0x9F
    jbe .skip_tr
    cmp al, 0xE0
    jb .not_dbcs
    cmp al, 0xFC
    ja .not_dbcs
.skip_tr:
    cmp byte [si], 0
    je .done_scan
    inc si
    jmp .scan
.not_dbcs:
    cmp al, '\'
    jne .scan
    mov bx, si                  ; points right after '\'
    jmp .scan
.done_scan:
    test bx, bx
    jz .clear
    dec bx
    mov byte [bx], 0
    jmp .out
.clear:
    mov byte [tmp_dir_path], 0
.out:
    pop si
    pop bx
    pop ax
    ret

; resolve_dir_path: DS=CS, SI=path (without drive prefix)
; Returns CF=0, AX = target cluster (and tmp_dir_cl, tmp_dir_path set), else CF=1.
resolve_dir_path:
    push bx
    push cx
    push dx
    push si
    push di
    push es

    push cs
    pop es

    ; Absolute path if starts with '\' or '/'
    cmp byte [si], '\'
    je .abs
    cmp byte [si], '/'
    je .abs
    ; Relative: start from current drive's CWD
    call get_cwd_cl_ax
    mov [tmp_dir_cl], ax
    push si
    call get_cwd_path_si
    mov di, tmp_dir_path
.cp_init:
    lodsb
    stosb
    test al, al
    jnz .cp_init
    pop si
    jmp .skip_sep
.abs:
    mov word [tmp_dir_cl], 0
    mov byte [tmp_dir_path], 0

.skip_sep:
    cmp byte [si], '\'
    je .adv_sep
    cmp byte [si], '/'
    je .adv_sep
    jmp .chk_end
.adv_sep:
    inc si
    jmp .skip_sep
.chk_end:
    cmp byte [si], 0
    je .ok

    ; Extract next segment into seg_buf (uppercased, DBCS-safe)
    mov di, seg_buf
    xor cx, cx
.ext:
    lodsb
    test al, al
    jz .ext_done_nul
    cmp al, '\'
    je .ext_done
    cmp al, '/'
    je .ext_done
    cmp al, 0x81
    jb .ext_asc
    cmp al, 0x9F
    jbe .ext_dbcs
    cmp al, 0xE0
    jb .ext_asc
    cmp al, 0xFC
    ja .ext_asc
.ext_dbcs:
    cmp cx, 13
    jae .ext_dbcs_skip
    stosb
    inc cx
.ext_dbcs_skip:
    lodsb
    test al, al
    jz .ext_done_nul
    cmp cx, 14
    jae .ext
    stosb
    inc cx
    jmp .ext
.ext_asc:
    cmp al, 'a'
    jb .ext_store
    cmp al, 'z'
    ja .ext_store
    sub al, 32
.ext_store:
    cmp cx, 14
    jae .ext
    stosb
    inc cx
    jmp .ext
.ext_done_nul:
    dec si                      ; keep SI pointing at NUL
.ext_done:
    mov byte [di], 0

    ; "." -> no-op
    cmp byte [seg_buf], '.'
    jne .not_dot
    cmp byte [seg_buf + 1], 0
    je .skip_sep
    ; ".." -> parent
    cmp byte [seg_buf + 1], '.'
    jne .not_dot
    cmp byte [seg_buf + 2], 0
    jne .not_dot
    cmp word [tmp_dir_cl], 0
    je .skip_sep                ; parent of root is root
    push si
    mov di, sfn_buf
    mov word [di], 0x2E2E       ; ".."
    add di, 2
    mov cx, 9
    mov al, ' '
    rep stosb
    mov ax, [tmp_dir_cl]
    call dir_find_subdir_cl
    pop si
    jc .fail
    mov [tmp_dir_cl], ax
    call cwd_path_pop
    jmp .skip_sep

.not_dot:
    push si
    mov si, seg_buf
    mov di, ext_empty
    call parse_sfn_name
    mov ax, [tmp_dir_cl]
    call dir_find_subdir_cl
    pop si
    jc .fail
    mov [tmp_dir_cl], ax
    call cwd_path_append
    jmp .skip_sep

.ok:
    mov ax, [tmp_dir_cl]
    clc
    jmp .out
.fail:
    stc
.out:
    pop es
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    ret

; split_dir_and_pat: splits CS:sfn_raw_buf (may have "X:") into optional
; dir_part_buf (has_dir_part=1) and returns SI pointing to filename pattern.
split_dir_and_pat:
    push ax
    push bx
    push cx
    push di
    push es

    push cs
    pop es
    mov byte [has_dir_part], 0
    mov si, sfn_raw_buf
    cmp byte [si], 0
    je .done
    cmp byte [si + 1], ':'
    jne .scan_init
    add si, 2
.scan_init:
    mov bx, si                  ; start of path (after optional "X:")
    xor di, di                  ; last sep offset + 1 (0 = none)
    mov cx, bx
.scan:
    mov al, [bx]
    test al, al
    jz .scan_done
    cmp al, 0x81
    jb .not_dbcs
    cmp al, 0x9F
    jbe .skip_tr
    cmp al, 0xE0
    jb .not_dbcs
    cmp al, 0xFC
    ja .not_dbcs
.skip_tr:
    inc bx
    cmp byte [bx], 0
    je .scan_done
    inc bx
    jmp .scan
.not_dbcs:
    cmp al, '\'
    je .mark
    cmp al, '/'
    je .mark
    inc bx
    jmp .scan
.mark:
    inc bx
    mov di, bx                  ; points right after sep
    jmp .scan
.scan_done:
    test di, di
    jz .no_dir
    mov byte [has_dir_part], 1
    ; Copy [CX .. DI-1] to dir_part_buf; if only "\" then keep "\"
    mov si, cx
    mov bx, di
    sub bx, cx                  ; length including trailing sep
    mov di, dir_part_buf
    cmp bx, 1
    jne .copy_dir
    mov byte [di], '\'
    mov byte [di + 1], 0
    mov si, cx
    inc si
    jmp .done
.copy_dir:
    dec bx                      ; strip trailing sep
    push cx
    mov cx, bx
    cmp cx, 62
    jbe .cd_ok
    mov cx, 62
.cd_ok:
    rep movsb
    mov byte [di], 0
    pop cx
    inc si                      ; skip trailing sep -> filename pattern
    jmp .done
.no_dir:
    mov si, cx
.done:
    pop es
    pop di
    pop cx
    pop bx
    pop ax
    ret

cwd_clusters:   dw 0, 0, 0
ren_old_cl:  dw 0
ren_old_idx: dw 0
ren_ent_buf: times 32 db 0
cur_op_dir_cl:     dw 0
last_found_size_lo: dw 0
last_found_size_hi: dw 0
dir_last_lba:       dw 0
ftab_dir_cl:        times FTAB_SLOTS dw 0
ftab_size_hi:       times FTAB_SLOTS dw 0
ftab_pos_hi:        times FTAB_SLOTS dw 0
lseek_slot:         db 0
lseek_is_eof:       db 0
lseek_old_lo:       dw 0
lseek_old_hi:       dw 0
lseek_old_step_lo:  dw 0
lseek_old_step_hi:  dw 0
lseek_prev_drv:     db 0xFF
lseek_prev_slot:    db 0xFF
lseek_prev_step_lo: dw 0
lseek_prev_step_hi: dw 0
lseek_prev_cl:      dw 0
lseek_eof_drv:      db 0xFF
lseek_eof_slot:     db 0xFF
lseek_eof_sz_lo:    dw 0
lseek_eof_sz_hi:    dw 0
lseek_eof_cl:       dw 0

lseek_cache_inv:
    mov byte [cs:lseek_prev_drv], 0xFF
    mov byte [cs:lseek_eof_drv], 0xFF
    ret

; ftab_slot_word_idx: SI -> ftab slot; returns BX = slot_index * 2 (preserves AX,CX,DX,SI)
ftab_slot_word_idx:
    push ax
    push cx
    push dx
    mov ax, si
    sub ax, ftab
    xor dx, dx
    mov cx, 12
    div cx
    mov bx, ax
    shl bx, 1
    pop dx
    pop cx
    pop ax
    ret

; div_u32_u16: divides unsigned DX:AX by BX (BX > 0); returns 32-bit quotient in DX:AX
div_u32_u16:
    push cx
    mov cx, ax                  ; save lo
    mov ax, dx                  ; hi
    xor dx, dx
    div bx                      ; AX = q_hi, DX = r_hi
    push ax                     ; save q_hi
    mov ax, cx                  ; DX:AX = (r_hi:lo)
    div bx                      ; AX = q_lo
    pop dx                      ; DX:AX = q_hi:q_lo
    pop cx
    ret

; dir_flush_last_sub: write TMP_SEG back to [dir_last_lba] (1 sector)
dir_flush_last_sub:
    push ax
    push cx
    push dx
    mov ax, [cs:dir_last_lba]
    mov cx, 1
    mov dx, TMP_SEG
    call fd_write_sectors
    pop dx
    pop cx
    pop ax
    ret

; resolve_sfn_parent_dir: splits CS:sfn_raw_buf, resolves parent dir cluster,
; sets [cur_op_dir_cl], and parses filename into sfn_buf (default ext empty).
; CF=1 if dir missing.
resolve_sfn_parent_dir:
    push di
    mov di, ext_empty
    call resolve_sfn_parent_dir_ext
    pop di
    ret

; resolve_sfn_parent_dir_ext: same as resolve_sfn_parent_dir with DI = default ext ptr.
resolve_sfn_parent_dir_ext:
    push si
    push di
    call split_dir_and_pat
    cmp byte [has_dir_part], 0
    je .use_cwd
    push si
    mov si, dir_part_buf
    call resolve_dir_path
    pop si
    jc .fail
    jmp .got_cl
.use_cwd:
    call get_cwd_cl_ax
.got_cl:
    mov [cur_op_dir_cl], ax
    pop di
    push di
    call parse_sfn_name
    mov ax, [cur_op_dir_cl]
    clc
    jmp .out
.fail:
    stc
.out:
    pop di
    pop si
    ret

; find_dir_sfn_entry: searches sfn_buf in AX=dir_cluster (0=root).
; Returns CF=0, AX=first_cluster, DX=dir_idx, ES:SI -> 32B entry,
; and updates last_found_dir_idx / last_found_size_lo.
find_dir_sfn_entry:
    push bx
    push cx
    push di
    mov cx, ax                  ; CX = dir_cluster
    xor bx, bx                  ; BX = entry index
.loop:
    mov ax, cx
    call dir_read_entry         ; ES:SI -> entry
    jc .nf
    mov al, [es:si]
    test al, al
    jz .nf
    cmp al, 0xE5
    je .next
    test byte [es:si + 11], 0x18
    jnz .next
    push cx
    push si
    mov di, si
    mov si, sfn_buf
    mov cx, 11
    repe cmpsb
    pop si
    pop cx
    je .found
.next:
    inc bx
    jmp .loop
.nf:
    stc
    jmp .out
.found:
    mov dx, bx
    mov [last_found_dir_idx], dx
    mov ax, [es:si + 28]
    mov [last_found_size_lo], ax
    mov ax, [es:si + 30]
    mov [last_found_size_hi], ax
    mov ax, [es:si + 26]
    clc
.out:
    pop di
    pop cx
    pop bx
    ret

; find_free_dir_slot: finds first 0x00 or 0xE5 slot in AX=dir_cluster (0=root).
; Extends subdirectory cluster chains automatically when full.
; Returns CF=0, DX=dir_idx, ES:SI -> 32B slot.
find_free_dir_slot:
    push bx
    push cx
    push di
    mov cx, ax
    xor bx, bx
.loop:
    mov ax, cx
    call dir_read_entry
    jc .full
    mov al, [es:si]
    test al, al
    jz .ok
    cmp al, 0xE5
    je .ok
    inc bx
    jmp .loop
.full:
    test cx, cx
    jz .fail                    ; root directory is fixed-size
    ; Walk subdirectory chain to last valid cluster
    push dx
    push bx
    mov ax, cx
.walk_last:
    mov bx, ax                  ; BX = prev valid cluster
    call next_fat12_cluster
    cmp ax, 2
    jb .got_last
    call is_eoc_cluster
    jc .got_last
    jmp .walk_last
.got_last:
    ; BX = last cluster of subdirectory; allocate, zero & write new cluster BEFORE linking (MS-DOS safe order)
    push bx                     ; save last cluster
    call alloc_free_cluster     ; marks new_cl as EOC in FAT
    pop bx                      ; BX = last cluster
    jc .ext_fail
    push bx                     ; save last cluster
    push ax                     ; save new cluster
    ; Zero TMP_SEG for the new cluster and write it to disk
    mov word [cs:tmp_cache_cl], 0
    call get_cluster_bytes
    push cx
    mov cx, ax
    shr cx, 1                   ; word count = cluster_bytes / 2
    mov ax, TMP_SEG
    mov es, ax
    xor di, di
    xor ax, ax
    rep stosw
    pop cx
    pop ax                      ; AX = new cluster
    push ax                     ; keep new cluster
    push cx
    call cl_to_lba_cx
    mov dx, TMP_SEG
    call fd_write_sectors
    pop cx
    pop ax                      ; AX = new cluster
    pop bx                      ; BX = last cluster
    jnc .link_new
    ; Write failed: roll back by freeing new cluster (last cluster stays EOC)
    xor dx, dx
    call set_fat12_cluster
    jmp .ext_fail
.link_new:
    ; Link last_cl -> new_cl in FAT (new_cl is already marked EOC)
    mov dx, ax
    mov ax, bx
    call set_fat12_cluster
    ; Re-read entry BX (first slot of newly appended cluster) into TMP_SEG
    pop bx
    pop dx
    mov ax, cx
    call dir_read_entry
    jc .fail
    jmp .ok
.ext_fail:
    pop bx
    pop dx
.fail:
    stc
    jmp .out
.ok:
    mov dx, bx
    clc
.out:
    pop di
    pop cx
    pop bx
    ret

; ftab_sync_dir_entry: SI -> ftab slot; writes first_cluster (+26) and size_lo (+28/+30)
; to either ROOT_SEG (dir_cl==0) or subdirectory sector via dir_read_entry/dir_flush_last_sub.
ftab_sync_dir_entry:
    push ax
    push bx
    push cx
    push dx
    push si
    push es
    ; slot index = (SI - ftab) / 12
    mov ax, si
    sub ax, ftab
    xor dx, dx
    mov cx, 12
    div cx                      ; AX = slot index
    mov bx, ax
    shl bx, 1
    mov ax, [cs:ftab_dir_cl + bx] ; AX = dir_cluster (0=root)
    mov bx, [si + 10]           ; BX = dir_idx
    test ax, ax
    jnz .sub
    cmp bx, 192
    jae .sub_root_ext
    mov dx, ROOT_SEG
    mov es, dx
    push cx
    mov cl, 5
    shl bx, cl
    pop cx
    mov dx, [si + 2]
    mov [es:bx + 26], dx
    mov dx, [si + 6]
    mov [es:bx + 28], dx
    push bx
    call ftab_slot_word_idx
    mov dx, [cs:ftab_size_hi + bx]
    pop bx
    mov [es:bx + 30], dx
    mov ax, [si + 10]
    call mark_root_dirty_idx
    jmp .ok
.sub_root_ext:
    xor ax, ax
.sub:
    push si                     ; save ftab slot ptr
    call dir_read_entry         ; ES:SI -> 32B entry in TMP_SEG
    pop bx                      ; BX = ftab slot ptr
    jc .err
    mov dx, [bx + 2]
    mov [es:si + 26], dx
    mov dx, [bx + 6]
    mov [es:si + 28], dx
    push si
    mov si, bx
    call ftab_slot_word_idx
    mov dx, [cs:ftab_size_hi + bx]
    pop si
    mov [es:si + 30], dx
    call dir_flush_last_sub
    jc .err
.ok:
    clc
    jmp .out
.err:
    stc
.out:
    pop es
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; load_chain_to_seg: AX=first_cluster, DX=load_seg (advances seg per cluster)
load_chain_to_seg:
    push ax
    push bx
    push cx
    push dx
.loop:
    cmp ax, 2
    jb .done
    call is_eoc_cluster
    jc .done
    push ax
    push dx
    call cl_to_lba_cx           ; AX=LBA, CX=sectors/cluster
    pop dx                      ; DX=dest seg
    push dx
    call fd_read_sectors
    pop dx
    jc .pop_done
    pop ax
    push ax
    call get_cluster_bytes      ; AX=cluster bytes
    mov cl, 4
    shr ax, cl                  ; paragraphs per cluster
    add dx, ax
    pop ax
    call next_fat12_cluster
    jmp .loop
.pop_done:
    add sp, 2
.done:
    pop dx
    pop cx
    pop bx
    pop ax
    ret

; fcb_find_impl: AH=11h (FindFirst) / 12h (FindNext), DS:DX = normal or extended (FFh) FCB
; Returns AL=00h on match (writes unopened FCB dir entry to DTA), AL=FFh on failure.
fcb_find_impl:
    push ds
    pop es
    mov bx, dx                  ; ES:BX = caller FCB start
    xor cl, cl                  ; CL = is_ext (0=normal, 1=extended)
    xor ch, ch                  ; CH = attr_mask
    cmp byte [es:bx], 0xFF
    jne .ff_not_ext
    mov cl, 1
    mov ch, [es:bx + 6]         ; extended search attr
    add bx, 7                   ; ES:BX -> drive byte + 11B pattern
.ff_not_ext:
    ; Copy 11-byte wildcard pattern to CS:ff_pat
    push es
    push bx
    mov si, bx
    inc si
    push cs
    pop ds
    mov di, ff_pat
    push cx
    mov cx, 11
.ff_cp_pat:
    mov al, [es:si]
    mov [di], al
    inc si
    inc di
    loop .ff_cp_pat
    pop cx
    pop bx
    pop es

    ; Save original cur_drive
    mov dl, [cur_drive]
    push dx                     ; [sp] = saved cur_drive

    cmp ah, 0x12
    je .ff_next

    ; AH=11h FindFirst
    mov al, [es:bx]             ; 0=default, 1=A:, 2=B:, ...
    test al, al
    jnz .ff_drv_given
    mov al, [cur_drive]
    inc al
.ff_drv_given:
    cmp al, 1
    jb .ff_fail_pop
    cmp al, 26
    ja .ff_fail_pop
    mov [ff_drive], al          ; 1-based drive
    dec al
    mov [cur_drive], al
    call get_cwd_cl_ax
    mov [ff_dir_cl], ax
    mov word [ff_idx], 0
    mov [ff_attr], ch           ; low byte = attr_mask
    mov [ff_attr + 1], cl       ; high byte = is_ext
    jmp .ff_scan_init

.ff_next:
    ; AH=12h FindNext: restore state from FCB reserved bytes (+0x0C..+0x12)
    mov ax, [es:bx + 0x0C]
    mov [ff_idx], ax
    mov ax, [es:bx + 0x0E]
    mov [ff_dir_cl], ax
    mov al, [es:bx + 0x10]
    mov [ff_drive], al
    mov ch, [es:bx + 0x11]
    mov cl, [es:bx + 0x12]
    mov [ff_attr], ch
    mov [ff_attr + 1], cl
    test al, al
    jz .ff_fail_pop
    dec al
    mov [cur_drive], al

.ff_scan_init:
    push es
    push bx
    call load_fat_and_root
    jc .ff_fail_pop2

.ff_loop:
    mov bx, [ff_idx]
    inc word [ff_idx]
    mov ax, [ff_dir_cl]
    call dir_read_entry         ; ES:SI = 32B entry, CF=1 at end
    jc .ff_fail_pop2
    mov al, [es:si]
    test al, al
    jz .ff_fail_pop2
    cmp al, 0xE5
    je .ff_loop
    mov al, [es:si + 11]        ; entry attr
    cmp al, 0x0F                ; skip LFN slot
    je .ff_loop

    ; Attribute match:
    mov ah, [ff_attr]           ; search attr mask
    cmp ah, 0x08
    je .ff_chk_vol_only
    test al, 0x08               ; skip volume label unless mask == 0x08
    jnz .ff_loop
    and al, 0x16                ; H(02)|S(04)|D(10)
    not ah
    test al, ah
    jnz .ff_loop
    jmp .ff_chk_name
.ff_chk_vol_only:
    test al, 0x08
    jz .ff_loop

.ff_chk_name:
    mov cx, 11
    mov di, ff_pat
    push si
.ff_mc:
    mov al, [di]
    cmp al, '?'
    je .ff_m_ok
    cmp al, [es:si]
    jne .ff_m_fail
.ff_m_ok:
    inc di
    inc si
    loop .ff_mc
    pop si
    jmp .ff_matched
.ff_m_fail:
    pop si
    jmp .ff_loop

.ff_matched:
    ; Copy 32-byte raw dir entry from ES:SI to kernel tmp (ff_tmp_ent via stack)
    sub sp, 32
    mov di, sp
    push cx
    mov cx, 16
.ff_save_ent:
    mov ax, [es:si]
    mov [ss:di], ax
    add si, 2
    add di, 2
    loop .ff_save_ent
    pop cx

    ; Write DTA (dta_seg:dta_off)
    mov ax, [dta_seg]
    mov es, ax
    mov di, [dta_off]
    cmp byte [ff_attr + 1], 0   ; is_ext?
    je .ff_dta_norm
    mov byte [es:di + 0], 0xFF
    mov word [es:di + 1], 0
    mov word [es:di + 3], 0
    mov byte [es:di + 5], 0
    mov al, [ff_attr]
    mov [es:di + 6], al
    add di, 7
.ff_dta_norm:
    mov al, [ff_drive]
    mov [es:di], al
    inc di
    mov si, sp
    push cx
    mov cx, 16
.ff_wr_ent:
    mov ax, [ss:si]
    mov [es:di], ax
    add si, 2
    add di, 2
    loop .ff_wr_ent
    pop cx
    add sp, 32

    ; Save scan cursor back to caller FCB (+0x0C..+0x12)
    pop bx
    pop es
    mov ax, [ff_idx]
    mov [es:bx + 0x0C], ax
    mov ax, [ff_dir_cl]
    mov [es:bx + 0x0E], ax
    mov al, [ff_drive]
    mov [es:bx + 0x10], al
    mov al, [ff_attr]
    mov [es:bx + 0x11], al
    mov al, [ff_attr + 1]
    mov [es:bx + 0x12], al

    pop dx
    mov [cur_drive], dl
    xor al, al
    ret

.ff_fail_pop2:
    pop bx
    pop es
.ff_fail_pop:
    pop dx
    mov [cur_drive], dl
    mov al, 0xFF
    ret

; fcb_open_impl: DS:DX = caller FCB -> fills +0E/+10/+14/+16/+20, AL=00h/FFh (SPEC-0052)
fcb_open_impl:
    push ds
    pop es
    mov bx, dx                  ; ES:BX = caller FCB
    call fcb_copy_sfn_to_buf
    push es
    push bx
    push cs
    pop ds
    call load_fat_and_root
    jc .nf_pop
    call find_root_entry_idx
    jc .nf_pop
    ; DX = dir_idx
    mov ax, ROOT_SEG
    mov es, ax
    mov cl, 5
    shl dx, cl
    mov di, dx
    mov ax, [es:di + 28]        ; size_lo
    mov cx, [es:di + 30]        ; size_hi
    mov dx, [es:di + 22]        ; time
    mov si, [es:di + 24]        ; date
    pop bx
    pop es                      ; ES:BX = caller FCB
    mov word [es:bx + 0x0E], 128
    mov [es:bx + 0x10], ax      ; size_lo
    mov [es:bx + 0x12], cx      ; size_hi
    mov [es:bx + 0x14], si      ; date
    mov [es:bx + 0x16], dx      ; time
    mov byte [es:bx + 0x20], 0  ; current record
    xor al, al
    ret
.nf_pop:
    add sp, 4
    mov al, 0xFF
    ret

; fcb_copy_sfn_to_buf: DS:DX = caller FCB -> copies 11B from +1 to CS:sfn_buf
fcb_copy_sfn_to_buf:
    push ax
    push cx
    push si
    push di
    push es
    push cs
    pop es
    mov si, dx
    inc si
    mov di, sfn_buf
    mov cx, 11
    rep movsb
    pop es
    pop di
    pop si
    pop cx
    pop ax
    ret

; fcb_delete_impl: DS:DX = caller FCB -> AL=00h/FFh
fcb_delete_impl:
    call fcb_copy_sfn_to_buf
    push cs
    pop ds
    call load_fat_and_root
    jc .nf
    call find_root_entry_idx
    jc .nf
    push dx
    call free_fat12_chain
    pop dx
    mov ax, ROOT_SEG
    mov es, ax
    mov cl, 5
    shl dx, cl
    mov di, dx
    mov byte [es:di], 0xE5
    call sync_fat_and_root
    xor al, al
    ret
.nf:
    mov al, 0xFF
    ret

; fcb_create_impl: DS:DX = caller FCB -> AL=00h/FFh
fcb_create_impl:
    push ds
    pop es                      ; ES = caller DS
    mov bx, dx                  ; ES:BX = caller FCB
    call fcb_copy_sfn_to_buf
    push cs
    pop ds
    call load_fat_and_root
    jc .nf
    call find_root_entry_idx
    jc .new
    push dx
    call free_fat12_chain
    pop dx
    jmp .init
.new:
    call find_free_root_slot
    jc .nf
.init:
    push es
    push bx
    push dx
    mov ax, ROOT_SEG
    mov es, ax
    mov ax, dx
    mov cl, 5
    shl ax, cl
    mov di, ax
    xor ax, ax
    mov cx, 16
    push di
    rep stosw
    pop di
    mov si, sfn_buf
    mov cx, 11
    rep movsb
    mov byte [es:di], 0x20      ; archive attr
    pop dx
    mov ax, dx
    call mark_root_dirty_idx
    call sync_fat_and_root
    pop bx
    pop es                      ; ES:BX = caller FCB
    mov word [es:bx + 0x0E], 128
    mov word [es:bx + 0x10], 0
    mov word [es:bx + 0x12], 0
    mov byte [es:bx + 0x20], 0
    xor al, al
    ret
.nf:
    mov al, 0xFF
    ret

; fcb_rename_impl: DS:DX = caller FCB (+01 old 11B, +11 new 11B) -> AL=00h/FFh
fcb_rename_impl:
    push ds
    pop es
    mov bx, dx                  ; ES:BX = caller FCB
    call fcb_copy_sfn_to_buf
    push es
    push bx
    push cs
    pop ds
    call load_fat_and_root
    jc .nf_pop
    call find_root_entry_idx
    jc .nf_pop
    ; DX = dir_idx
    pop bx
    pop es                      ; ES:BX = caller FCB
    push dx
    push es
    pop ds                      ; DS:BX = caller FCB
    push cs
    pop es
    mov si, bx
    add si, 0x11                ; new 11B SFN
    mov di, sfn_buf
    mov cx, 11
    rep movsb
    push cs
    pop ds
    pop dx
    mov ax, ROOT_SEG
    mov es, ax
    mov cl, 5
    shl dx, cl
    mov di, dx
    mov si, sfn_buf
    mov cx, 11
    rep movsb
    call sync_fat_and_root
    xor al, al
    ret
.nf_pop:
    add sp, 4
    mov al, 0xFF
    ret

; fcb_filesize_impl: DS:DX = caller FCB -> sets +21..+24, AL=00h/FFh
fcb_filesize_impl:
    push ds
    pop es
    mov bx, dx                  ; ES:BX = caller FCB
    call fcb_copy_sfn_to_buf
    push es
    push bx
    push cs
    pop ds
    call load_fat_and_root
    jc .nf_pop
    call find_root_entry_idx
    jc .nf_pop
    mov ax, ROOT_SEG
    mov es, ax
    mov cl, 5
    shl dx, cl
    mov di, dx
    mov ax, [es:di + 28]        ; size_lo
    pop bx
    pop es                      ; ES:BX = caller FCB
    mov cx, [es:bx + 0x0E]      ; rec_size
    test cx, cx
    jnz .div_ok
    mov cx, 128
    mov [es:bx + 0x0E], cx
.div_ok:
    xor dx, dx
    test ax, ax
    jz .zero
    add ax, cx
    dec ax
    div cx
.zero:
    mov [es:bx + 0x21], ax
    mov word [es:bx + 0x23], 0
    xor al, al
    ret
.nf_pop:
    add sp, 4
    mov al, 0xFF
    ret

; fcb_parse_impl: DS:SI = input str, ES:DI = 37B FCB, AL = flags
; Returns AL=00h (no wild), 01h (wild), FFh (invalid drive), DS:SI past token
fcb_parse_impl:
    push bx
    push cx
    push dx
    push di
    mov bl, al                  ; BL = flags
    xor bh, bh                  ; BH = wild flag (0 or 1)

    ; Skip leading spaces/tabs if bit 0 set
    test bl, 0x01
    jz .no_skip
.skip:
    mov al, [si]
    cmp al, ' '
    je .sk_next
    cmp al, 9
    je .sk_next
    jmp .no_skip
.sk_next:
    inc si
    jmp .skip
.no_skip:
    ; Init drive=0 and 11 spaces
    mov byte [es:di], 0
    push di
    inc di
    mov cx, 11
    mov al, ' '
    rep stosb
    pop di

    ; Check optional "X:"
    cmp byte [si + 1], ':'
    jne .parse_name
    mov al, [si]
    cmp al, 'a'
    jb .du
    cmp al, 'z'
    ja .du
    sub al, 32
.du:
    cmp al, 'A'
    jb .bad_drv
    cmp al, 'B'
    ja .bad_drv
    sub al, 'A' - 1             ; 1=A:, 2=B:
    mov [es:di], al
    add si, 2

.parse_name:
    mov cx, 0                   ; pos in base (0..7)
.n_loop:
    mov al, [si]
    call fcb_is_delim
    je .done
    cmp al, '.'
    je .parse_ext_start
    inc si
    cmp al, '*'
    je .n_star
    cmp al, '?'
    jne .n_char
    mov bh, 1
.n_char:
    cmp al, 'a'
    jb .n_st
    cmp al, 'z'
    ja .n_st
    sub al, 32
.n_st:
    cmp cx, 8
    jae .n_loop
    push bx
    mov bx, cx
    mov [es:di + 1 + bx], al
    pop bx
    inc cx
    jmp .n_loop
.n_star:
    mov bh, 1
.n_star_l:
    cmp cx, 8
    jae .n_loop
    push bx
    mov bx, cx
    mov byte [es:di + 1 + bx], '?'
    pop bx
    inc cx
    jmp .n_star_l

.parse_ext_start:
    inc si
    xor cx, cx
.e_loop:
    mov al, [si]
    call fcb_is_delim
    je .done
    cmp al, '.'
    je .done
    inc si
    cmp al, '*'
    je .e_star
    cmp al, '?'
    jne .e_char
    mov bh, 1
.e_char:
    cmp al, 'a'
    jb .e_st
    cmp al, 'z'
    ja .e_st
    sub al, 32
.e_st:
    cmp cx, 3
    jae .e_loop
    push bx
    mov bx, cx
    mov [es:di + 9 + bx], al
    pop bx
    inc cx
    jmp .e_loop
.e_star:
    mov bh, 1
.e_star_l:
    cmp cx, 3
    jae .e_loop
    push bx
    mov bx, cx
    mov byte [es:di + 9 + bx], '?'
    pop bx
    inc cx
    jmp .e_star_l

.done:
    mov al, bh
    pop di
    pop dx
    pop cx
    pop bx
    ret
.bad_drv:
    mov al, 0xFF
    pop di
    pop dx
    pop cx
    pop bx
    ret

fcb_is_delim:
    cmp al, 0
    je .yes
    cmp al, ' '
    je .yes
    cmp al, 9
    je .yes
    cmp al, 0x0D
    je .yes
    cmp al, 0x0A
    je .yes
    cmp al, '/'
    je .yes
    cmp al, '\'
    je .yes
    cmp al, ','
    je .yes
    cmp al, ';'
.yes:
    ret

cwd_paths:      times 192 db 0
ff_dir_cl:      dw 0
dir_scan_cl:    dw 0
dir_filter_on:  db 0
dir_wide_on:    db 0
dir_pause_on:   db 0
dir_col_cnt:    db 0
dir_line_cnt:   db 0
dir_arg_buf:    times 64 db 0
dir_filter_sfn: times 11 db 0
tmp_dir_cl:     dw 0
tmp_dir_path:   times 64 db 0
dir_part_buf:   times 64 db 0
seg_buf:        times 16 db 0
has_dir_part:   db 0

kernel_end:

; ============================================================================
; One-shot Boot Relocator (runs at 0060:0000, NOT copied to high memory)
; ============================================================================

relocator:
    cli
    push cs
    pop ds
    cmp al, 0x80
    jne .after_hdd
    cmp bx, 0x4844              ; "HD" magic from hd_ipl.asm
    jne .after_hdd
    mov byte [disk_is_hdd], 1
    mov [disk_part_lo], dx
    mov [disk_part_hi], cx
.after_hdd:
    mov bl, al                  ; save boot_dev in BL
    mov dx, 0x2000              ; temp boot stack well above KERNEL.SYS (0060:0000..<=1060:0000)
    mov ss, dx
    mov sp, 0x0FFE
    cld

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
    mov bp, 0x9000              ; dest_seg = TOP of conventional RAM (32KB headroom: 90000..97FFF, below FAT_SEG)
    mov bh, 0                   ; hma_mode = 0
    mov dx, 0x9F00              ; kernel stack right below TVRAM (9F000..9FFFF)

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
