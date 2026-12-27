def recent_items(history):
    found = {}
    for name in reversed(history):
        label = name.strip()
        if label and label.casefold() not in found:
            found[label.casefold()] = label
    return list(found.values())[:3]
