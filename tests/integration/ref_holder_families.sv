package ref_holder_families_pkg;
  typedef int Words[$];
  class First;
    virtual function int alpha(input int tag, ref Words values);
      if (tag != 9) $fatal(1, "input preceding Ref was not preserved");
      values.push_back(1);
      return 10;
    endfunction
    virtual function int beta(output int reported, ref Words values);
      reported = 20;
      values.push_back(10);
      return 20;
    endfunction
    function void adjust(ref int value);
      value += 10000;
    endfunction
    function int exercise_alpha();
      Words values = '{5};
      int result = alpha(9, values);
      return result + values.sum();
    endfunction
    function int exercise_beta();
      Words values = '{7};
      int reported;
      int result = beta(reported, values);
      if (reported != 20) $fatal(1, "output preceding Ref was not copied back");
      return result + values.sum();
    endfunction
  endclass
  class Second;
    function int combine(ref int first, ref int second, const ref int increment);
      first += increment;
      second += 2 * increment;
      return first + second;
    endfunction
    virtual function int gamma(inout int marker, ref Words values);
      marker += 7;
      values.push_back(100);
      return 30;
    endfunction
    virtual function int delta(ref Words values);
      values.push_back(1000);
      return 40;
    endfunction
    function void adjust(ref int value);
      value += 20000;
    endfunction
    function int exercise_gamma();
      Words values = '{11};
      int marker = 2;
      int result = gamma(marker, values);
      if (marker != 9) $fatal(1, "inout preceding Ref was not copied back");
      return result + values.sum();
    endfunction
    function int exercise_delta();
      Words values = '{13};
      int result = delta(values);
      return result + values.sum();
    endfunction
  endclass
  class Scalar;
    virtual function int first(ref int value);
      value += 2;
      return 10;
    endfunction
    virtual function int second(ref int value);
      value += 5;
      return 20;
    endfunction
    function int exercise_first();
      int value = 1;
      int result = first(value);
      return result + value;
    endfunction
    function int exercise_second();
      int value = 3;
      int result = second(value);
      return result + value;
    endfunction
  endclass
endpackage
