"""Share compatible task service loops and routes in their original SV class."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import re

from .generated_names import name_for


@dataclass
class _Table:
    source: str
    static: bool
    declarations: dict
    routes: tuple
    operation: str
    state: str
    dispatch: tuple
    marker: str
    pump: tuple | None = None

    def call(self, row):
        slot, helper, arguments = row
        return helper + '(' + ', '.join((*arguments, self.operation, self.state + '.ok',
                                        self.state + '.reply', self.state + '.error')) + ');'

    def inline(self):
        return [f'        case ({self.state}.slot)',
                *(f'          {json.dumps(row[0])}: {self.call(row)}' for row in self.routes),
                '          default: begin', *('    ' + line for line in self.dispatch),
                '          end', '        endcase']


class TaskPumpRoutes:
    def __init__(self):
        self.tables = []
        self.by_marker = {}

    def add(self, method, refs, routes, operation, state, dispatch):
        from .inheritance import _sv_parameters
        from dataclasses import replace

        marker = f'_svx__TASK_PUMP_ROUTES_{len(self.tables)}'
        declarations = {p.name: _sv_parameters(replace(method, parameters=(p,))) for p in refs}
        table = _Table(method.canonical_id, method.is_static, declarations, tuple(routes),
                       operation, state, tuple(dispatch), marker)
        self.tables.append(table)
        self.by_marker[marker] = table
        return [marker]

    def attach_pump(self, marker, lines, accessors):
        self.by_marker[marker].pump = tuple(lines), tuple(accessors)

    def _whole_pumps(self):
        groups = defaultdict(list)
        for table in self.tables:
            if table.pump is None or any(re.search(r'\btype\b|[{}]', value)
                                         for value in table.declarations.values()):
                continue
            routes = tuple(sorted((('_svx__invoke:' + table.source if slot == '_svx__invoke' else slot),
                                   helper, arguments) for slot, helper, arguments in table.routes))
            normal = tuple((parameter, access, bool(context)) for parameter, access, context in table.pump[1])
            key = table.static, tuple(table.declarations.items()), routes, normal, any(
                slot == '_svx__invoke' for slot, _, _ in table.routes)
            groups[key].append(table)
        replacements, helpers = {}, []
        for key, tables in groups.items():
            if len(tables) < 2:
                continue
            static, declarations, routes, normal, has_self = key
            table = tables[0]
            state, operation = table.state, table.operation
            parameters = ', '.join(value for _, value in declarations)
            source_index = '_svx__source_index'
            pending = '_svx__capture_pending'
            route_index = '_svx__route_index'
            handled = '_svx__lease_handled'
            name = name_for(('whole_task_pump', key), 'ref_pump')
            contexts = {parameter: f'_svx__context_{index}' for index, (parameter, _, contextual)
                        in enumerate(normal) if contextual}
            formals = ', '.join((*[value for _, value in declarations],
                                 f'input _svx__ref_task_state {state}', f'input int {source_index}',
                                 *(f'input string {value}' for value in contexts.values()),
                                 f'output bit {pending}', f'output svx_field_operation {operation}'))
            helpers.extend([f'    {"static " if static else ""}task {name}({formals});',
                            f'      bit {handled};', f'      int {route_index};', f'      {pending} = 0;',
                            '      forever begin', f'        {state}._svx__next_task({operation});',
                            f'        if (!{state}.ok || {state}.done) return;',
                            f'        case ({state}.slot)'])
            for index, (slot, _, _) in enumerate(routes):
                helpers.append(f'          {json.dumps(slot)}: {route_index} = '
                               f'({source_index} == {index}) ? -1 : {index};')
            if has_self:
                helpers.append(f'          "_svx__invoke": {route_index} = {source_index};')
            helpers.extend([f'          default: {route_index} = -1;', '        endcase',
                            f'        case ({route_index})'])
            for index, row in enumerate(routes):
                helpers.append(f'          {index}: {table.call(row)}')
            helpers.extend(['          default: begin',
                            f'            {state}._svx__service_lease({operation}, {handled});',
                            f'            if (!{handled}) begin', f'              case ({state}.slot)'])
            for parameter, access, contextual in normal:
                context = ', ' + contexts[parameter] if contextual else ''
                helpers.extend([f'                {json.dumps(parameter)}: begin',
                                f'                  if ({operation}.code == 7) begin {pending} = 1; return; end',
                                f'                  {state}.reply = {access}({parameter}, {operation}, '
                                f'{state}.ok, {state}.error{context});', '                end'])
            helpers.extend([f'                default: begin {pending} = 1; return; end',
                            '              endcase', '            end', '          end', '        endcase',
                            f'        if (!{state}.ok) return;', '      end', '    endtask', ''])
            for current in tables:
                # The source-specific activation still owns all original refs;
                # only capture requests leave the common request loop.
                source = next((index for index, row in enumerate(routes)
                               if row[0] == '_svx__invoke:' + current.source), -1) if has_self else -1
                actuals = ', '.join((*current.declarations.keys(), current.state, str(source),
                                     *(context[2:] for _, _, context in current.pump[1] if context),
                                     pending, current.operation))
                original = current.pump[0]
                wrapper = [*original[:2], f'      svx_field_operation {current.operation};',
                           f'      bit {pending};', f'      {name}({actuals});',
                           f'      if (!{pending}) return;', *current.dispatch[2:-1],
                           f'      if (!{current.state}.ok) return;', '    endtask', '']
                replacements[current.marker] = wrapper
        return replacements, helpers

    def finish(self, lines):
        from .inheritance import _sv_generated_names

        whole, whole_helpers = self._whole_pumps()
        groups = defaultdict(list)
        for table in self.tables:
            if table.marker in whole:
                continue
            targets = tuple(sorted(table.source if route == '_svx__invoke' else route[13:]
                                   for route, _, _ in table.routes))
            groups[table.static, targets].append(table)
        replacements, helpers = {}, []
        for (static, targets), tables in groups.items():
            if len(tables) < 3 or len(targets) < 4:
                continue
            variants = defaultdict(Counter)
            for table in tables:
                for row in table.routes:
                    if row[0] != '_svx__invoke':
                        variants[row[0]][row] += 1
            common = []
            dependencies = {}
            for counter in variants.values():
                row, uses = counter.most_common(1)[0]
                declarations = {argument: tables[0].declarations.get(argument) for argument in row[2]}
                if (uses < 2 or any(value is None or re.search(r'\btype\b|[{}]', value)
                                    for value in declarations.values()) or
                        any(any(table.declarations.get(argument) != declaration
                                for argument, declaration in declarations.items()) for table in tables)):
                    continue
                common.append(row)
                dependencies.update(declarations)
            if not common:
                continue
            common_set = set(common)
            exceptions = {table.marker: tuple(row for row in table.routes if row not in common_set)
                          for table in tables}
            # Include the new helper and each caller's guard/fallback overhead.
            if sum(len(table.routes) for table in tables) <= len(common) + sum(map(len, exceptions.values())) + 3 * len(tables):
                continue
            ordered = tuple((name, declaration) for name, declaration in tables[0].declarations.items()
                            if name in dependencies)
            name = name_for(('task_pump_routes', static, ordered, tuple(common)), 'root_dispatch')
            formals = ', '.join((*[declaration for _, declaration in ordered],
                                 'input svx_field_operation _svx__operation',
                                 'input _svx__ref_task_state _svx__state', 'output bit _svx__handled'))
            helper = _Table('', static, {}, tuple(common), '_svx__operation', '_svx__state', (), '')
            helpers.extend([f'    {"static " if static else ""}task {name}({formals});',
                            '      _svx__handled = 1;', '      case (_svx__state.slot)',
                            *(f'        {json.dumps(row[0])}: {helper.call(row)}' for row in common),
                            '        default: _svx__handled = 0;', '      endcase', '    endtask', ''])
            common_slots = {row[0] for row in common}
            for table in tables:
                missing = common_slots - {row[0] for row in table.routes}
                handled = _sv_generated_names(set(table.declarations) | {table.operation, table.state},
                                              ('_svx__root_handled',))['_svx__root_handled']
                arguments = ', '.join((*[parameter for parameter, _ in ordered],
                                       table.operation, table.state, handled))
                call = name + '(' + arguments + ');'
                guarded = ([f'              if (' + ' || '.join(
                    f'{table.state}.slot == {json.dumps(slot)}' for slot in sorted(missing)) + ')',
                            f'                {handled} = 0;', f'              else {call}']
                           if missing else ['              ' + call])
                replacements[table.marker] = [f'        case ({table.state}.slot)',
                    *(f'          {json.dumps(row[0])}: {table.call(row)}' for row in exceptions[table.marker]),
                    '          default: begin', f'              bit {handled};', *guarded,
                    f'              if (!{handled}) begin',
                    *('        ' + line for line in table.dispatch),
                    '              end', '          end', '        endcase']
        for table in self.tables:
            replacements.setdefault(table.marker, table.inline())
        result, index = [], 0
        while index < len(lines):
            line = lines[index]
            if line in whole:
                table = self.by_marker[line]
                original = table.pump[0]
                position = original.index(line)
                assert result[-position:] == list(original[:position])
                del result[-position:]
                suffix = original[position + 1:]
                assert tuple(lines[index + 1:index + 1 + len(suffix)]) == suffix
                result.extend(whole[line])
                index += len(suffix) + 1
                continue
            replacement = replacements.get(line)
            result.extend([line] if replacement is None else replacement)
            index += 1
        return [*result, *whole_helpers, *helpers]
