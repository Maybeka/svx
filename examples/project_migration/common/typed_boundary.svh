task automatic request_bridge();
  MigrationRequest request;
  forever begin
    svx_get_MigrationRequest("migration.bus.req", request);
    // Flat value records in this protocol are never looked up by object number.
    svtypes_pkg::unregister_object(request.__svtypes_object_number);
    requests.put(request);
    if (request.stop) break;
  end
endtask

task automatic response_bridge();
  MigrationResponse response;
  forever begin
    responses.get(response);
    svx_put_MigrationResponse("migration.bus.rsp", response);
    svtypes_pkg::unregister_object(response.__svtypes_object_number);
    if (response.stop) break;
  end
endtask

task automatic monitor_bridge();
  MigrationObservation observation;
  forever begin
    observations.get(observation);
    svx_put_MigrationObservation("migration.bus.mon", observation);
    svtypes_pkg::unregister_object(observation.__svtypes_object_number);
    if (observation.stop) break;
  end
endtask
