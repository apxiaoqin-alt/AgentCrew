def booked_minutes(times):
    total = 0
    for minute in range(60):
        for end in range(1, len(times), 2):
            if times[end - 1] <= minute < times[end]:
                total += 1
                break
    return total
