def decision(attempts: int) -> str:
    return "retry" if 0 <= attempts < 3 else "stop"
