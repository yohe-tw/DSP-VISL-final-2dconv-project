// Inputs change on falling edges. Sample transfers at rising edges before NBA.
`timescale 1ns/1ps
`default_nettype none
`ifndef CORE
    `define CORE conv3x3_parallel
`endif
module tb_conv3x3 #(parameter LANES=1, TILE=0);
    localparam W = 32, OW = W-2, N = OW*OW;
    reg clk = 0, rst = 1;
    wire in_ready, out_valid;
    reg in_valid = 0;
    localparam WIDTH = TILE ? 128 : 72*LANES;
    reg [WIDTH-1:0] window, previous;
    reg signed [31:0] results [0:N-1];
    integer idx, trace, warm;
    generate
        if (LANES==2) begin : overlap
            integer row;
            always @(posedge clk)
                if (!rst && in_valid && in_ready)
                    for (row=0; row<3; row=row+1)
                        if (window[24*row+8 +: 16] !== window[72+24*row +: 16])
                            $fatal(1,"Overlapping bytes differ");
        end
    endgenerate
    reg [71:0] weights;
    wire [32*LANES-1:0] out_data;

    `CORE dut (.clk(clk), .rst(rst), .in_valid(in_valid), .in_ready(in_ready),
               .window(window), .weights(weights), .out_valid(out_valid), .out_data(out_data));
    always #10 clk = ~clk;

    reg [7:0] image [0:W*W-1];
    reg [7:0] kernel [0:8];
    reg signed [31:0] expected [0:N-1];
    integer accepted_at [0:N-1];
    integer sent = 0, received = 0, cycle = 0;
    integer first_out = -1, last_out = -1;
    integer idle = 0, blocked = 0;
    integer i, r, c, fd, lane, latency, ii, next_ready = 0;
    reg held = 0, gaps, prev_fire = 0;
    reg signed [31:0] sample;

    initial #2000000 $fatal(1,"Watchdog");
    initial begin
        gaps = $test$plusargs("gaps");
        if (!$value$plusargs("latency=%d",latency)) latency = 0;
        if (!$value$plusargs("ii=%d",ii)) ii = 0;
        if ($test$plusargs("wave")) begin
            $dumpfile("wave.vcd");
            $dumpvars(0, tb_conv3x3);
        end
        $readmemh("image.hex", image);
        $readmemh("kernel.hex", kernel);
        $readmemh("expected.hex", expected);
        fd = $fopen("actual.hex", "w");
        if (!fd) $fatal(1, "Cannot open actual.hex");
        for (i=0; i<9; i=i+1)
            weights[8*i +: 8] = kernel[i];
        repeat (2) @(posedge clk);
        @(negedge clk);
        if (out_valid !== 1'b0) $fatal(1, "out_valid during reset");
        rst = 0;

        trace = $fopen("accept.txt","w");
        if ($test$plusargs("restart")) begin
            window = 0;
            in_valid = 1;
            warm = 0;
            while (warm < (ii==0 ? 16 : 1)) begin
                @(posedge clk);
                if (in_ready) warm = warm+1;
                @(negedge clk);
            end
            rst = 1;
            in_valid = 0;
            @(negedge clk);
            rst = 0;
            repeat (6) begin
                @(posedge clk);
                if (out_valid !== 0 || in_ready !== 1) $fatal(1,"Reset residue");
                @(negedge clk);
            end
        end
        // Keep an offered window stable until accepted, including for folded cores.
        while (received < N) begin
            if (!held) begin
                in_valid = (sent < N) && !(gaps && (cycle % 5 == 4));
                window = 'x;
                if (in_valid && TILE) begin
                    r = (sent/60)*2;
                    c = (sent%60)/2;
                    for (i=0; i<16; i=i+1)
                        window[8*i +: 8] = image[(r+i/4)*W+c+i%4];
                end else if (in_valid) begin
                    r = sent / OW;
                    c = sent % OW;
                    for (lane=0; lane<LANES; lane=lane+1)
                        for (i=0; i<9; i=i+1)
                            window[72*lane+8*i +: 8] = image[(r+i/3)*W + c+lane+i%3];
                end
            end
            @(posedge clk);
            if ((^in_ready === 1'bx) || (^out_valid === 1'bx))
                $fatal(1, "Unknown handshake at cycle %0d", cycle);
            if (ii && in_ready != (cycle >= next_ready))
                $fatal(1, "Wrong in_ready for II=%0d at cycle %0d", ii, cycle);
            if (latency && out_valid != (received < sent && cycle == accepted_at[received]+latency))
                $fatal(1, "Wrong out_valid for latency=%0d at cycle %0d",latency,cycle);
            if (held && (!in_valid || window !== previous)) $fatal(1,"Changed window");
            previous = window;
            held = in_valid && !in_ready;
            prev_fire = in_valid && in_ready;
            if (held) blocked = blocked + 1;
            if (!in_valid && sent < N) idle = idle + 1;
            if (prev_fire) begin
                $fdisplay(trace,"%0d",cycle);
                accepted_at[sent] = cycle;
                sent = sent + LANES;
                next_ready = cycle + ii;
            end
            if (out_valid) begin
                if (received >= sent) $fatal(1, "Unexpected output at cycle %0d", cycle);
                if (received == 0) first_out = cycle;
                last_out = cycle;
                for (lane=0; lane<LANES; lane=lane+1) begin
                    idx = TILE ? (received/60)*60 + ((received%60)/4)*2 +
                                 (lane/2)*30 + lane%2 : received;
                    sample = out_data[32*lane +: 32];
                    if ((^sample === 1'bx) || sample !== expected[idx])
                        $fatal(1, "Mismatch row=%0d col=%0d expected=%0d actual=%0d cycle=%0d",
                               idx/OW, idx%OW, $signed(expected[idx]), sample, cycle);
                    results[idx] = sample;
                    received = received + 1;
                end
            end
            if (cycle >= 100*N)
                $fatal(1, "Timeout sent=%0d received=%0d", sent, received);
            cycle = cycle + 1;
            @(negedge clk);
        end
        in_valid = 0;
        repeat (16) begin
            @(posedge clk);
            if (out_valid !== 1'b0) $fatal(1, "Extra output after frame");
        end
        if (sent != N) $fatal(1,"Missing input");
        for (i=0;i<N;i=i+1) $fdisplay(fd,"%08x",results[i]);
        $fclose(trace);
        $fclose(fd);
        $display("PASS %0d/%0d latency=%0d frame_cycles=%0d output_span=%0d idle=%0d blocked=%0d",
                 received, N, first_out-accepted_at[0], last_out, last_out-first_out+1, idle, blocked);
        $finish;
    end
endmodule
`default_nettype wire
