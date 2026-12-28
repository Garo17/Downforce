"""Pack DF-89 carcass shear alongside the existing GPU contact parameters."""


def pack_flex(wheels, flex):
    for wheel, (lateral, longitudinal) in zip(wheels, flex, strict=True):
        if not wheel[3, 2]:
            # Punctured and bent corners have their own contact model.
            continue
        across = round(32 * min(1.0, max(-1.0, lateral)))
        along = round(32 * min(1.0, max(-1.0, longitudinal)))
        if across or along:
            # The two road-normal coordinates stay within (-2, 2). The
            # shader separates them from the biased multiples of four.
            wheel[3, 0] += 4 * (across + 33)
            wheel[3, 1] += 4 * (along + 33)
