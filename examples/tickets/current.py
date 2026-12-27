def queue_for(minutes):
    if minutes >= 30:
        return "priority"
    return "standard"
