module tb;
  final if (review_pkg::watched != null) begin
    $display("FINAL_FIRST_CHILD_N=%0d TAG=%0d",review_pkg::watched.child_n(),review_pkg::watched.tag());
    $display("FINAL_COLLECTIONS_INTACT=%0d",review_pkg::watched.intact());
  end
  import svx_pkg::*;
  review_pkg::Item raw;
  string err;
  svtypes_pkg::remote_ref invalid_ref;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    raw = new();
    invalid_ref = new("sv://review_pkg/Item", 64'h7fffffffffffffff);
    if (svx_class_reference#(review_pkg::Item,"sv://review_pkg/Item")::decode(invalid_ref,raw,err)) $fatal;
    $display("REJECTED_DECODE_DEST_IS_NULL=%0d",raw == null);
    svx_load("entry");
    svx_start("review.run");
    svx_shutdown();
    $display("ARCH_SIM_END");
    $finish;
  end
endmodule
