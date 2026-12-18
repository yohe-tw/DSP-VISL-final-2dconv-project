`timescale 1ns/1ps
`default_nettype none
// Select a vertical transform row before the horizontal transform.
module wino_tile (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [127:0] window,
    input wire [71:0] weights,
    output reg out_valid,
    output reg [127:0] out_data
);
    reg [1:0] phase;
    reg [127:0] pixels;
    reg [71:0] kernel;
    assign in_ready = !rst && phase==0;
    wire take = in_ready && in_valid;
    wire [127:0] d = phase==0 ? window : pixels;
    wire [71:0] k = phase==0 ? weights : kernel;
    wire signed [9:0] a [0:3], v [0:3];
    wire signed [11:0] b [0:2], u [0:3];
    wire signed [21:0] p [0:3];
    genvar j;
    generate
        for (j=0; j<4; j=j+1) begin : vertical
            wire signed [9:0] x0 = $signed(d[8*j +: 8]);
            wire signed [9:0] x1 = $signed(d[32+8*j +: 8]);
            wire signed [9:0] x2 = $signed(d[64+8*j +: 8]);
            wire signed [9:0] x3 = $signed(d[96+8*j +: 8]);
            assign a[j] = phase==0 ? x0-x2 : phase==1 ? x1+x2 :
                          phase==2 ? x2-x1 : x1-x3;
            if (j<3) begin : weight
                wire signed [11:0] g0 = $signed(k[8*j +: 8]);
                wire signed [11:0] g1 = $signed(k[24+8*j +: 8]);
                wire signed [11:0] g2 = $signed(k[48+8*j +: 8]);
                assign b[j] = phase==0 ? g0<<<1 : phase==1 ? g0+g2+g1 :
                              phase==2 ? g0+g2-g1 : g2<<<1;
            end
            assign p[j] = v[j]*u[j];
        end
    endgenerate
    assign v[0]=a[0]-a[2];
    assign v[1]=a[1]+a[2];
    assign v[2]=a[2]-a[1];
    assign v[3]=a[1]-a[3];
    assign u[0]=b[0]<<<1;
    assign u[1]=b[0]+b[2]+b[1];
    assign u[2]=b[0]+b[2]-b[1];
    assign u[3]=b[2]<<<1;
    wire signed [31:0] h [0:1];
    assign h[0]=p[0]+p[1]+p[2];
    assign h[1]=p[1]-p[2]-p[3];
    generate
        for (j=0; j<2; j=j+1) begin : inverse
            reg signed [31:0] top, bottom;
            wire signed [31:0] last = bottom-h[j];
            always @(posedge clk) begin
                if (rst) begin
                    top <= 0;
                    bottom <= 0;
                    out_data[j*32 +: 32] <= 0;
                    out_data[64+j*32 +: 32] <= 0;
                end else case (phase)
                    0: if (take) top <= h[j];
                    1: begin
                        top <= top+h[j];
                        bottom <= h[j];
                    end
                    2: begin
                        top <= top+h[j];
                        bottom <= bottom-h[j];
                    end
                    3: begin
                        out_data[j*32 +: 32] <= top >>> 2;
                        out_data[64+j*32 +: 32] <= last >>> 2;
`ifndef SYNTHESIS
                        if ({top[1:0],last[1:0]} !== 4'b0) $fatal(1,"Inexact tile");
`endif
                    end
                endcase
            end
        end
    endgenerate
    always @(posedge clk) begin
        if (rst) begin
            phase <= 0;
            out_valid <= 0;
            pixels <= 0;
            kernel <= 0;
        end else begin
            if (take) begin
                pixels <= window;
                kernel <= weights;
            end
            if (take || phase!=0) phase <= phase+1'b1;
            out_valid <= phase==3;
        end
    end
endmodule
`default_nettype wire
