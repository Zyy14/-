import Foundation

struct KoSeededRNG {
    private var state: UInt64

    init(seed: UInt64) {
        state = seed == 0 ? 0x9E37_79B9_7F4A_7C15 : seed
    }

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }

    mutating func nextInt(upperBound: Int) -> Int {
        guard upperBound > 0 else { return 0 }
        return Int(next() % UInt64(upperBound))
    }

    mutating func chance(_ probability: Int) -> Bool {
        nextInt(upperBound: 100) < probability
    }

    mutating func shuffled<T>(_ array: [T]) -> [T] {
        var copy = array
        for i in stride(from: copy.count - 1, through: 1, by: -1) {
            let j = nextInt(upperBound: i + 1)
            copy.swapAt(i, j)
        }
        return copy
    }
}
