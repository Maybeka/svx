// SPDX-License-Identifier: Apache-2.0
interface vif_cycle_left;
  typedef virtual vif_cycle_left Self;
  typedef virtual vif_cycle_right.access Peer;
  typedef Self SelfQueue[$];
  int tag = 10;
  int hidden;

  function automatic Self echo(input Self value);
    return value;
  endfunction

  function automatic Peer peer(input Peer value);
    return value;
  endfunction

  task automatic cycle_queue(input SelfQueue value, output SelfQueue result);
    #1ns;
    result = value;
  endtask

  modport access(input tag, import echo, peer, cycle_queue);
endinterface

interface vif_cycle_right;
  typedef virtual vif_cycle_left Peer;
  int tag = 20;
  int hidden;

  function automatic Peer peer(input Peer value);
    return value;
  endfunction

  modport access(input tag, import peer);
endinterface

package vif_cycle_api;
  virtual vif_cycle_left left_view;
  virtual vif_cycle_right.access right_view;

  function automatic virtual vif_cycle_left left();
    return left_view;
  endfunction

  function automatic virtual vif_cycle_right.access right();
    return right_view;
  endfunction
endpackage
