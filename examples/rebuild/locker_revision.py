def parcel_slots(count):
    if count == 0:
        return 0
    complete_groups = (count - 1) // 18
    remainder = count - 18 * complete_groups
    return 4 * complete_groups + (remainder + 5) // 6
