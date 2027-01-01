"""The recursive filters the app needs, in numpy alone.

scipy.signal did this job at about 98 MB installed, for four functions.

A recursive filter needs its own last output for every sample, which in
plain Python is far too slow. But it is linear, so a run of BLOCK samples
can be worked out at once: what the run's input does on its own, plus
what the state left by the run before it still adds. Both are matrix
products, and only the state is carried from run to run in a loop. The
result is the same filter, not an approximation of it.
"""

import numpy as np

BLOCK = 128


class Filter:
    """A cascade of second-order sections, each (b0, b1, b2, a0, a1, a2).

    Holds only the design, never the signal, so one can be shared: the
    state is passed in and handed back.
    """

    def __init__(self, sections):
        order = 2 * len(sections)
        # The whole cascade as one system: state' = A state + B x,
        # y = C state + D x. Each section is fed the output so far.
        A, B = np.zeros((order, order)), np.zeros(order)
        C, D = np.zeros(order), 1.0
        for i, section in enumerate(sections):
            b0, b1, b2, _, a1, a2 = np.asarray(section, dtype=np.float64) / section[3]
            first, second = 2 * i, 2 * i + 1
            for row, gain in ((first, b1 - a1 * b0), (second, b2 - a2 * b0)):
                A[row] += gain * C
                B[row] = gain * D
            A[first, first] -= a1
            A[first, second] += 1.0
            A[second, first] -= a2
            C, D = b0 * C, b0 * D
            C[first] += 1.0

        powers = [np.eye(order)]
        for _ in range(BLOCK):
            powers.append(A @ powers[-1])
        self._powers = np.array(powers)
        # What a starting state adds to each output sample of a run.
        self._from_state = C @ self._powers[:BLOCK]
        # What each input sample leaves in the state at the end of a run.
        self._to_state = self._powers[BLOCK - 1::-1] @ B
        # What each input sample (row) adds to each output sample (column).
        impulse = np.concatenate([[D], self._from_state[:-1] @ B])
        lag = np.arange(BLOCK)[None, :] - np.arange(BLOCK)[:, None]
        self._direct = np.where(lag >= 0, impulse[np.maximum(lag, 0)], 0.0)
        self._settled = np.linalg.solve(np.eye(order) - A, B)

    def settled(self, sample):
        """The state after a long run of one (channels,) sample, so a
        filter started on it does not thump while it fills."""
        return np.asarray(sample, dtype=np.float64)[:, None] * self._settled

    def run(self, data, state=None):
        """Filter (frames, channels). Returns the result, in the input's
        dtype, and the state to pass in with the next block."""
        frames, channels = data.shape
        out = np.empty_like(data)
        if state is None:
            state = np.zeros((channels, len(self._settled)))
        runs = frames // BLOCK
        whole = runs * BLOCK
        if runs:
            x = data[:whole].T.reshape(channels, runs, BLOCK).astype(np.float64)
            added = (x @ self._to_state).transpose(1, 0, 2)
            states = np.empty_like(added)
            step = self._powers[BLOCK].T
            for i in range(runs):
                states[i] = state
                state = state @ step + added[i]
            y = x @ self._direct
            y += states.transpose(1, 0, 2) @ self._from_state.T
            out[:whole] = y.reshape(channels, whole).T
        left = frames - whole
        if left:
            x = data[whole:].T.astype(np.float64)
            out[whole:] = (x @ self._direct[:left, :left]
                           + state @ self._from_state[:left].T).T
            state = state @ self._powers[left].T + x @ self._to_state[BLOCK - left:]
        return out, state


def highpass(cutoff_hz, sample_rate):
    """Second-order Butterworth high-pass."""
    k = np.tan(np.pi * cutoff_hz / sample_rate)
    den = 1 + np.sqrt(2) * k + k * k
    return Filter([(1 / den, -2 / den, 1 / den,
                    1.0, 2 * (k * k - 1) / den, (1 - np.sqrt(2) * k + k * k) / den)])


def bandpass(low_hz, high_hz, sample_rate):
    """Fourth-order Butterworth band-pass (eight poles, four sections)."""
    low = np.tan(np.pi * low_hz / sample_rate)
    high = np.tan(np.pi * high_hz / sample_rate)
    centre = np.sqrt(low * high)
    # Each section is scaled to pass the centre of the band at unity.
    z = (1 + 1j * centre) / (1 - 1j * centre)
    sections = []
    for angle in (5 * np.pi / 8, 7 * np.pi / 8):
        # A low-pass pole becomes two band-pass ones, then the bilinear
        # transform takes each to the z plane.
        half = np.exp(1j * angle) * (high - low) / 2
        root = np.sqrt(half * half - centre * centre)
        for s in (half + root, half - root):
            pole = (1 + s) / (1 - s)
            a1, a2 = -2 * pole.real, abs(pole) ** 2
            gain = abs((z * z + a1 * z + a2) / (z * z - 1))
            sections.append((gain, 0.0, -gain, 1.0, a1, a2))
    return Filter(sections)
