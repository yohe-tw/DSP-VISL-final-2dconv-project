`timescale 1ns/1ps
`default_nettype none
// Single-entry output buffer, with consume and refill allowed on the same edge.
// mode 0: repeated windows, 1: columns with horizontal reuse, 2: raster stream.
// Each input transfer consumes read_count bytes, starting at pixels[7:0].
// bandwidth encodes 0/1/2 for an 8/24/72 bit port. The raster engine uses 8.
module conv_front #(parameter MODE=0, LANES=1) (
    input wire clk, rst, src_valid,
    output wire src_ready,
    input wire [1:0] bandwidth,
    input wire [71:0] pixels,
    output wire [3:0] read_count,
    output reg window_valid,
    input wire window_ready,
    output wire [72*LANES-1:0] window
);
    localparam COLS = LANES + 2;
    assign src_ready = !rst && (!window_valid || window_ready);
    wire take = src_valid && src_ready;
    wire emit;

    always @(posedge clk) begin
        if (rst) window_valid <= 0;
        else if (src_ready) window_valid <= src_valid && emit;
    end

    genvar lane, row, col;
    generate
        if (MODE == 2) begin : raster
            // At each accepted pixel the taps are exactly 32 and 64 samples old.
            reg [511:0] history;
            reg [8*COLS-1:0] top, mid, bot;
            reg [4:0] x, y;
            assign read_count = 1;
            assign emit = (y >= 2) && (x >= COLS-1) && (LANES == 1 || x[0]);
            always @(posedge clk) begin
                if (rst) begin
                    x <= 0;
                    y <= 0;
                end else if (take) begin
                    history <= {history[503:0],pixels[7:0]};
                    top <= {history[511:504],top[8*COLS-1:8]};
                    mid <= {history[255:248],mid[8*COLS-1:8]};
                    bot <= {pixels[7:0],bot[8*COLS-1:8]};
                    x <= x + 1'b1;
                    if (x == 31) y <= y + 1'b1;
                end
            end
            for (lane=0; lane<LANES; lane=lane+1) begin : pack
                assign window[72*lane +: 72] =
                    {bot[8*lane +: 24],mid[8*lane +: 24],top[8*lane +: 24]};
            end
        end else begin : burst
            // MODE 1 stores 3x3 (or 3x4) pixels in column order. Advancing by
            // LANES columns keeps two columns. Never reuse across row boundaries.
            localparam FULL = MODE == 0 ? 9*LANES : 3*COLS;
            localparam BITS = FULL*8;
            reg [BITS-1:0] buffer_q;
            reg [4:0] remaining, x;
            wire [3:0] limit = bandwidth == 0 ? 1 : (bandwidth == 1 ? 3 : 9);
            assign read_count = remaining < limit ? remaining[3:0] : limit;
            assign emit = (remaining == read_count);
            always @(posedge clk) begin
                if (rst) begin
                    remaining <= FULL;
                    x <= 0;
                end else if (take) begin
                    // Newest bytes enter at the high end, oldest leave at the low end.
                    case (read_count)
                        1: buffer_q <= {pixels[7:0],buffer_q[BITS-1:8]};
                        3: buffer_q <= {pixels[23:0],buffer_q[BITS-1:24]};
                        6: buffer_q <= {pixels[47:0],buffer_q[BITS-1:48]};
                        default: buffer_q <= {pixels, buffer_q} >> 72;
                    endcase
                    if (!emit) remaining <= remaining - read_count;
                    else if (MODE == 0 || x == 30-LANES) begin
                        remaining <= FULL;
                        x <= 0;
                    end else begin
                        remaining <= 3*LANES;
                        x <= x + LANES;
                    end
                end
            end
            if (MODE == 0) begin : direct
                assign window = buffer_q;
            end else begin : reuse
                for (lane=0; lane<LANES; lane=lane+1)
                    for (row=0; row<3; row=row+1)
                        for (col=0; col<3; col=col+1)
                            assign window[72*lane+8*(row*3+col) +: 8] =
                                buffer_q[8*((lane+col)*3+row) +: 8];
            end
        end
    endgenerate
endmodule
`default_nettype wire
