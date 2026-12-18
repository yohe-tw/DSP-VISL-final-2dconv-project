`timescale 1ns/1ps
`default_nettype none
module tb_system #(parameter MODE=0, LANES=1);
    localparam N = 900;
    localparam READS = MODE==0 ? N*9 : (MODE==1 ? 30*32*3 : 32*32);
    reg clk = 0, rst = 1, src_valid = 0, held = 0, gaps;
    reg [1:0] bandwidth;
    reg [71:0] pixels, weights;
    wire src_ready, out_valid;
    wire [3:0] read_count;
    wire [32*LANES-1:0] out_data;
`ifdef GATE_TOP
    `GATE_TOP dut (.*);
`else
    conv_system #(.MODE(MODE),.LANES(LANES)) dut (.*);
`endif
    always #10 clk = ~clk;

    reg [7:0] image [0:1023], kernel [0:8];
    reg signed [31:0] expected [0:N-1];
    reg signed [31:0] sample;
    integer cycle = 0, reads = 0, sent = 0, received = 0, busy = 0;
    integer starved = 0, blocked = 0, first_window = -1, first_output = -1;
    integer budget, i, lane, pos, addr, fd;
    reg prev_blocked = 0;
    reg [72*LANES-1:0] last_window;

    // External stream order is independent of the DUT's window assembly.
    function integer source_address(input integer n);
        integer p, tap;
        begin
            case (MODE)
                0: begin // Nine row-major bytes per output, no reuse.
                    p = n / 9;
                    tap = n % 9;
                    source_address = (p/30 + tap/3)*32 + p%30 + tap%3;
                end
                1: source_address = (n/96 + n%3)*32 + (n%96)/3; // vertical triples
                default: source_address = n; // single raster scan
            endcase
        end
    endfunction

    integer trace;
    initial begin
        trace = $fopen("accept.txt","w");
        if (!$value$plusargs("bits=%d",budget)) $fatal(1,"Pass +bits=8, 24 or 72");
        case (budget)
            8: bandwidth = 0;
            24: bandwidth = 1;
            72: bandwidth = 2;
            default: $fatal(1,"Invalid bandwidth");
        endcase
        gaps = $test$plusargs("gaps");
        if ($test$plusargs("wave")) begin
            $dumpfile("wave.vcd");
            $dumpvars(0,tb_system);
        end
        $readmemh("image.hex",image);
        $readmemh("kernel.hex",kernel);
        $readmemh("expected.hex",expected);
        fd = $fopen("actual.hex","w");
        if (!fd) $fatal(1,"Cannot open actual.hex");
        for (i=0;i<9;i=i+1) weights[i*8 +: 8] = kernel[i];
        repeat (2) @(posedge clk);
        @(negedge clk);
        rst = 0;
        while (received < N) begin
            if (!held) begin
                src_valid = (reads < READS) && !(gaps && cycle%5 == 4);
                pixels = 'x; // Unrequested bytes must never affect a result.
                if (src_valid) begin
                    if ((^read_count === 1'bx) || read_count == 0 ||
                        read_count*8 > budget || reads+read_count > READS)
                        $fatal(1,"Invalid request at cycle %0d, bytes=%0d",cycle,read_count);
                    for (i=0;i<read_count;i=i+1)
                        pixels[i*8 +: 8] = image[source_address(reads+i)];
                end
            end
            @(posedge clk);
            if ((^{src_ready,dut.window_valid,dut.window_ready,out_valid}) === 1'bx)
                $fatal(1,"Unknown handshake at cycle %0d",cycle);
            held = src_valid && !src_ready;
            if (src_valid && src_ready) begin
                reads = reads + read_count;
                busy = busy + 1;
            end

            if (prev_blocked && (!dut.window_valid || last_window !== dut.window))
                $fatal(1,"Window changed during stall");
            prev_blocked = dut.window_valid && !dut.window_ready;
            last_window = dut.window;
            if (prev_blocked) blocked = blocked + 1;
            if (sent < N && dut.window_ready && !dut.window_valid) starved = starved + 1;
            if (dut.window_valid && dut.window_ready) begin
                $fdisplay(trace,"%0d",cycle);
                if (sent >= N) $fatal(1,"Extra window");
                if (sent == 0) first_window = cycle;
                for (lane=0;lane<LANES;lane=lane+1) begin
                    pos = sent+lane;
                    for (i=0;i<9;i=i+1) begin
                        addr = (pos/30+i/3)*32 + pos%30 + i%3;
                        if (dut.window[72*lane+8*i +: 8] !== image[addr])
                            $fatal(1,"Wrong window pixel at output %0d tap %0d",pos,i);
                    end
                end
                sent = sent + LANES;
            end
            if (out_valid) begin
                if (received >= sent) $fatal(1,"Unsolicited output");
                if (received == 0) first_output = cycle;
                for (lane=0;lane<LANES;lane=lane+1) begin
                    sample = out_data[32*lane +: 32];
                    if ((^sample === 1'bx) || sample !== expected[received])
                        $fatal(1,"Mismatch at %0d, got %0d expected %0d",received,sample,expected[received]);
                    $fdisplay(fd,"%08x",sample);
                    received = received + 1;
                end
            end
            if (cycle > N*100) $fatal(1,"Timeout reads=%0d sent=%0d outputs=%0d",reads,sent,received);
            cycle = cycle + 1;
            @(negedge clk);
        end
        src_valid = 0;
        if (reads != READS || sent != N) $fatal(1,"Wrong transaction totals");
        repeat (16) begin
            @(posedge clk);
            if (out_valid !== 0 || dut.window_valid !== 0) $fatal(1,"Extra transfer");
        end
        $fclose(trace);
        $fclose(fd);
        $display("PASS %0d/%0d frame_cycles=%0d reads=%0d read_cycles=%0d first_window=%0d first_output=%0d starved=%0d blocked=%0d",
                 received,N,cycle-1,reads,busy,first_window,first_output,starved,blocked);
        $finish;
    end
endmodule
`default_nettype wire
