// Stateless sequence operations borrow native variables only during each call.
class _svx__ref_queue_storage #(type Native, type Element, type Wire);
  static function void replace_wire(ref Native value, const ref Wire wire_value);
    value = wire_value;
  endfunction
  static function void append(ref Native value, const ref Element item);
    value.push_back(item);
  endfunction
  static function void resize(ref Native value, input int length);
    Element default_value;
    while (value.size() > length) value.delete(value.size() - 1);
    while (value.size() < length) value.push_back(default_value);
  endfunction
  static function void insert(ref Native value, input int index, const ref Element item);
    if (index == value.size()) value.push_back(item);
    else value.insert(index, item);
  endfunction
  static function void remove(ref Native value, input int index);
    value.delete(index);
  endfunction
endclass

class _svx__ref_array_storage #(type Native, type Element, type Wire);
  static function void replace_wire(ref Native value, const ref Wire wire_value);
    value = wire_value;
  endfunction
  static function void append(ref Native value, const ref Element item);
    Native sequence_value = new[value.size() + 1](value);
    sequence_value[value.size()] = item;
    value = sequence_value;
  endfunction
  static function void resize(ref Native value, input int length);
    value = new[length](value);
  endfunction
  static function void insert(ref Native value, input int index, const ref Element item);
    Native sequence_value = new[value.size() + 1];
    for (int i = 0; i < index; i++) sequence_value[i] = value[i];
    sequence_value[index] = item;
    for (int i = index; i < value.size(); i++) sequence_value[i + 1] = value[i];
    value = sequence_value;
  endfunction
  static function void remove(ref Native value, input int index);
    Native sequence_value = new[value.size() - 1];
    for (int i = 0; i < index; i++) sequence_value[i] = value[i];
    for (int i = index + 1; i < value.size(); i++) sequence_value[i - 1] = value[i];
    value = sequence_value;
  endfunction
endclass

class _svx__ref_sequence #(type Native, type Element, type Wire,
                          type Packer, type ElementPacker, type Child, type Storage);
  static function void decode_into(ref Native value, ref byte unsigned payload[$], input string source_context,
      input string stage, input string item);
    Wire wire_value;
    int offset = 0;
    Packer::unpack(wire_value, payload, offset);
    svx_require_unpacked_all(source_context, stage, item, offset, payload.size());
    Storage::replace_wire(value, wire_value);
  endfunction

  static function chandle read(const ref Native value, input svx_field_operation operation,
      output bit ok, output string error, input int depth = 0);
    byte unsigned bytes[$];
    ok = 0;
    error = "";
    if (operation.path_kind.size() == depth) begin
      if (operation.code != 0) error = "unsupported deep field operation or missing payload";
      else begin
        Wire read_value = value;
        Packer::pack(read_value, bytes);
        ok = 1;
        return svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");
      end
    end else error = "unsupported or out-of-range deep field path";
    return null;
  endfunction

  static function chandle operate(ref Native value, input svx_field_operation operation,
      output bit ok, output string error, input string source_context, input int depth = 0);
    byte unsigned bytes[$];
    longint unsigned index;
    ok = 0;
    error = "";
    if (operation.path_kind.size() == depth) begin
      case (operation.code)
        0: begin
          Packer::pack(value, bytes);
          ok = 1;
        end
        1: if (operation.has_payload) begin
          decode_into(value, operation.payload, source_context, "field write", "field leaf");
          ok = 1;
        end
        4: if (operation.has_payload) begin
          Element item;
          Child::decode_into(item, operation.payload, source_context, "field append", "field element");
          Storage::append(value, item);
          ok = 1;
        end
        6: if (operation.has_payload) begin
          int length;
          int offset = 0;
          svtypes_pkg::int_packer::unpack(length, operation.payload, offset);
          svx_require_unpacked_all(source_context, "field resize", "field length", offset, operation.payload.size());
          if (length < 0) error = "field resize requires nonnegative length";
          else begin Storage::resize(value, length); ok = 1; end
        end
      endcase
      if (!ok && error == "") error = "unsupported deep field operation or missing payload";
    end else if (operation.path_kind.size() > depth && operation.path_kind[depth] == 2) begin
      index = operation.path_index[depth];
      if (operation.path_kind.size() == depth + 1 &&
          (operation.code == 2 || operation.code == 3 || operation.code == 5)) begin
        if (operation.code == 2 && operation.has_payload && index <= value.size()) begin
          Element item;
          Child::decode_into(item, operation.payload, source_context, "field insert", "field element");
          Storage::insert(value, index, item);
          ok = 1;
        end else if ((operation.code == 3 || operation.code == 5) && index < value.size()) begin
          if (operation.code == 5) ElementPacker::pack(value[index], bytes);
          Storage::remove(value, index);
          ok = 1;
        end else error = "unsupported or out-of-range sequence mutation";
      end else error = "unsupported or out-of-range deep field path";
    end else error = "unsupported or out-of-range deep field path";
    if (!ok) return null;
    return svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");
  endfunction

endclass
