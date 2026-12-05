"""Stable append-only schema ordering within the current effective capability set."""
from .authority import filter_definitions


def append_discovered(bot,base,all_tools,loaded,order):
    definitions={tool['function']['name']:tool for tool in filter_definitions(bot,all_tools,[])}
    seen={tool['function']['name'] for tool in base}
    known=set(order)
    order.extend(name for name in sorted(loaded) if name not in known)
    out=list(filter_definitions(bot,base,[]))
    for name in order:
        if name not in loaded or name in seen or name not in definitions or name in {'search_tools','invoke_tool','tool_invoke'}:continue
        out.append(definitions[name]);seen.add(name)
    return out
