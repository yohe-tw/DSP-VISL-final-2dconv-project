// Inputs change on falling edges. Sample transfers at rising edges before NBA.
`timescale 1ns/1ps
`default_nettype none
`ifndef CORE
    `define CORE conv3x3_parallel
`endif
module tb_conv3x3;
    localparam W = 32, OW = W-2, N = OW*OW;
    reg clk = 0, rst = 1;
    reg in_valid = 0;
    reg [71:0] window, weights;
    wire in_ready, out_valid;
    wire signed [31:0] out_data;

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
    integer i, r, c, fd;
    reg held = 0, gaps, baseline, prev_fire = 0;

    initial begin
        gaps = $test$plusargs("gaps");
        baseline = $test$plusargs("baseline");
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

        // Keep an offered window stable until accepted, including for folded cores.
        while (received < N) begin
            if (!held) begin
                in_valid = (sent < N) && !(gaps && (cycle % 5 == 4));
                if (in_valid) begin
                    r = sent / OW;
                    c = sent % OW;
                    for (i=0; i<9; i=i+1)
                        window[8*i +: 8] = image[(r+i/3)*W + c+i%3];
                end
            end
            @(posedge clk);
            if ((^in_ready === 1'bx) || (^out_valid === 1'bx))
                $fatal(1, "Unknown handshake at cycle %0d", cycle);
            if (baseline && (!in_ready || out_valid != prev_fire))
                $fatal(1, "Expected always-ready, latency=1 at cycle %0d", cycle);
            held = in_valid && !in_ready;
            prev_fire = in_valid && in_ready;
            if (held) blocked = blocked + 1;
            if (!in_valid && sent < N) idle = idle + 1;
            if (prev_fire) begin
                accepted_at[sent] = cycle;
                sent = sent + 1;
            end
            if (out_valid) begin
                if (received >= sent) $fatal(1, "Unexpected output at cycle %0d", cycle);
                if ((^out_data === 1'bx) || out_data !== expected[received])
                    $fatal(1, "Mismatch row=%0d col=%0d expected=%0d actual=%0d cycle=%0d",
                           received/OW, received%OW, $signed(expected[received]), out_data, cycle);
                $fdisplay(fd, "%08x", out_data);
                if (received == 0) first_out = cycle;
                last_out = cycle;
                received = received + 1;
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
        $fclose(fd);
        $display("PASS %0d/%0d latency=%0d frame_cycles=%0d output_span=%0d idle=%0d blocked=%0d",
                 received, N, first_out-accepted_at[0], last_out, last_out-first_out+1, idle, blocked);
        $finish;
    end
endmodule
`default_nettype wire
