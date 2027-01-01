import Foundation

enum Pointing {
    /// Only phrases that clearly point at something in view,
    /// so the camera turns on by itself for "turn off that lamp" but not "is it going to rain".
    static func pointsAtSomething(_ text: String) -> Bool {
        let words = text.lowercased()
            .components(separatedBy: CharacterSet.letters.union(CharacterSet(charactersIn: "'")).inverted)
            .filter { !$0.isEmpty }
        let strong: Set<String> = ["this", "these", "those", "look", "looking", "see", "seeing", "remember"]
        if !Set(words).isDisjoint(with: strong) { return true }
        let things: Set<String> = ["lamp", "light", "lights", "thing", "one", "device", "speaker", "tv", "switch", "plug", "room"]
        for (i, w) in words.enumerated() where w == "that" && i + 1 < words.count && things.contains(words[i + 1]) {
            return true
        }
        return words.contains("here") && words.contains("in")
    }
}
