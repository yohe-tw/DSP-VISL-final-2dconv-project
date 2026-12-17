# SKY130 HD TT 25C 1.8V. Time in ns, capacitance in pF.
set period_ns 20.0
create_clock -name clk -period $period_ns [get_ports clk]
set_clock_transition 0.10 [get_clocks clk]

# Synchronous reset, pixel window, weights and valid are external data.
set data_inputs [get_ports {rst in_valid window* weights*}]
set_input_delay -clock clk -max 0.50 $data_inputs
set_input_delay -clock clk -min 0.10 $data_inputs
set_input_transition 0.10 $data_inputs
set_output_delay -clock clk -max 0.50 [all_outputs]
set_output_delay -clock clk -min -0.05 [all_outputs]
set_load 0.005 [all_outputs]
