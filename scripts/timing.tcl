# The runner sets the same top and Liberty path as Yosys.
set core $::env(CONV_CORE)
read_liberty $::env(CONV_LIB)
read_verilog [file join build $core mapped.v]
link_design $core
read_sdc config/timing.sdc

puts "=== Clock and constraint coverage ==="
report_units
report_clock_properties [get_clocks clk]
check_setup -verbose
puts "=== Worst setup path ==="
report_checks -path_delay max -fields {slew cap input_pins} -digits 5
puts "=== Worst hold path ==="
report_checks -path_delay min -digits 5
report_worst_slack -max -digits 5
report_worst_slack -min -digits 5
puts "=== Electrical violations ==="
report_check_types -max_slew -max_capacitance -violators -digits 5
