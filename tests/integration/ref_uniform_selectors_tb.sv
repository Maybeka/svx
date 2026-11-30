module ref_uniform_selectors_tb;
  import svx_pkg::*;
  class ProbeCall extends _svx__ref_native_call;
  endclass
  function automatic void check_errors();
    ProbeCall invocation = new;
    ref_uniform_selectors_pkg::Words words = '{7};
    int amount = 3;
    svx_field_operation first_path = new;
    svx_field_operation second_path = new;
    invocation.method_id = "unknown";
    svx_mirror_sv_ref_uniform_selectors_pkg_FunctionDriver::_svx__field_FunctionDriver_ref_calls::_svx__hold_work0_value_invoke(
      words, words, amount, invocation, "source");
    assert (!invocation.ok && invocation.error == "unknown: no compatible captured/root Ref entry")
      else $fatal(1, "unknown target did not take priority: %s", invocation.error);

    invocation.method_id = "sv://ref_uniform_selectors_pkg/FunctionDriver#work1";
    invocation.ok = 1;
    svx_mirror_sv_ref_uniform_selectors_pkg_FunctionDriver::_svx__field_FunctionDriver_ref_calls::_svx__hold_work0_value_invoke(
      words, words, amount, invocation, "source");
    assert (!invocation.ok && invocation.error == {invocation.method_id, ": wrong captured/root Ref argument count"})
      else $fatal(1, "wrong argument count: %s", invocation.error);

    invocation.ref_ids = '{999999, -3};
    invocation.ok = 1;
    svx_mirror_sv_ref_uniform_selectors_pkg_FunctionDriver::_svx__field_FunctionDriver_ref_calls::_svx__hold_work0_value_invoke(
      words, words, amount, invocation, "source");
    assert (!invocation.ok && invocation.error == {invocation.method_id, ".words: incompatible or retired native Ref slot"})
      else $fatal(1, "retired slot: %s", invocation.error);

    invocation.ref_ids = '{0, -3};
    invocation.field_paths = '{first_path, second_path};
    invocation.ok = 1;
    svx_mirror_sv_ref_uniform_selectors_pkg_FunctionDriver::_svx__field_FunctionDriver_ref_calls::_svx__hold_work0_value_invoke(
      words, words, amount, invocation, "source");
    assert (!invocation.ok && invocation.error == {invocation.method_id, ": incompatible captured/root receiver"})
      else $fatal(1, "receiver check: %s", invocation.error);
    assert (words.size() == 1 && words[0] == 7 && amount == 3)
      else $fatal(1, "failure mutated an actual");
    $display("REF_UNIFORM_SELECTORS_ERRORS_PASS");
  endfunction
  initial begin
    check_errors();
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_uniform_selectors_entry");
    svx_start("ref_uniform_selectors.run");
    svx_shutdown();
    $display("REF_UNIFORM_SELECTORS_NATIVE_PASS");
    $finish;
  end
endmodule
