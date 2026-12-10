import Foundation

/// regroup 生成的 KoR* `class` 可随机继承的系统父类（仅无业务 required 方法的 UIKit/Foundation 类型）。
enum KoRegroupSystemSuperclass {
    struct Spec: Equatable {
        let name: String
        let weight: Int
        /// `staticMethods` 形态是否允许（UIView 系仅 singleton 可继承；staticMethods 仅 NSObject/UIResponder）。
        let allowsStaticMethods: Bool
        let extraImports: Set<String>
        let initTemplate: InitTemplate
    }

    enum InitTemplate: Equatable {
        /// NSObject / UIResponder：`override init()` + `super.init()`
        case minimal
        /// NSCoding 系 NSObject：`override init()` + `required init?(coder:)`
        case minimalCodable
        /// UIGestureRecognizer 系：`super.init(target: nil, action: nil)`
        case gestureRecognizer
        /// UIView 及子类：私有 `init()` 调 `super.init(frame:)`（不可 `override init()`）
        case viewFrame
        /// UITableViewCell：`init(style:reuseIdentifier:)` + `init?(coder:)`
        case tableViewCell
        /// UITableViewHeaderFooterView：`init(reuseIdentifier:)`（无 `init(frame:)` designated）
        case headerFooterView
        /// UICollectionView：`init(frame:collectionViewLayout:)`
        case collectionView
        /// UITableView：`init(frame:style:)`
        case tableView
    }

    static let catalog: [Spec] = [
        Spec(name: "NSObject", weight: 22, allowsStaticMethods: true, extraImports: [], initTemplate: .minimal),
        Spec(name: "UIResponder", weight: 18, allowsStaticMethods: true, extraImports: ["import UIKit"], initTemplate: .minimal),
        Spec(name: "UIView", weight: 14, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIControl", weight: 10, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UILabel", weight: 10, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIButton", weight: 8, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIImageView", weight: 8, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIStackView", weight: 7, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UITextField", weight: 7, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIScrollView", weight: 6, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIProgressView", weight: 5, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIActivityIndicatorView", weight: 5, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UISwitch", weight: 4, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UISlider", weight: 4, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UITableView", weight: 4, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .tableView),
        Spec(name: "UICollectionView", weight: 4, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .collectionView),
        Spec(name: "UITableViewCell", weight: 4, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .tableViewCell),
        Spec(name: "UICollectionReusableView", weight: 4, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIPageControl", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIStepper", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UISegmentedControl", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UICollectionViewCell", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UIToolbar", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UITableViewHeaderFooterView", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .headerFooterView),
        Spec(name: "UINavigationBar", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UITabBar", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .viewFrame),
        Spec(name: "UICollectionViewLayout", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .minimalCodable),
        Spec(name: "UICollectionViewFlowLayout", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .minimalCodable),
        Spec(name: "UIGestureRecognizer", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .gestureRecognizer),
        Spec(name: "UITapGestureRecognizer", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .gestureRecognizer),
        Spec(name: "UIPanGestureRecognizer", weight: 3, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .gestureRecognizer),
        Spec(name: "UILongPressGestureRecognizer", weight: 2, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .gestureRecognizer),
        Spec(name: "UISwipeGestureRecognizer", weight: 2, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .gestureRecognizer),
        Spec(name: "UIBarButtonItem", weight: 2, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .minimalCodable),
        Spec(name: "UITabBarItem", weight: 2, allowsStaticMethods: false, extraImports: ["import UIKit"], initTemplate: .minimalCodable),
    ]

    static let allNames: Set<String> = Set(catalog.map(\.name))

    static func spec(for name: String?) -> Spec? {
        guard let name else { return nil }
        return catalog.first { $0.name == name }
    }

    /// 仅 `singleton` / `staticMethods` 可继承；`instance` 需 `init(_: KoKernel)` 传参，跳过以免 init 链冲突。
    static func eligible(form: KoRegroupClassForm) -> [Spec] {
        switch form {
        case .instance:
            return []
        case .staticMethods:
            return catalog.filter(\.allowsStaticMethods)
        case .singleton:
            return catalog
        }
    }

    static func weightedPick(from candidates: [Spec], rng: inout KoSeededRNG) -> Spec? {
        var pool: [Spec] = []
        for item in candidates {
            let w = max(0, item.weight)
            pool.append(contentsOf: Array(repeating: item, count: w))
        }
        guard !pool.isEmpty else { return nil }
        return pool[rng.nextInt(upperBound: pool.count)]
    }

    static func parseLeadingSuperclass(from inheritedItems: [String]) -> (superclass: String?, protocols: [String]) {
        guard let first = inheritedItems.first else { return (nil, []) }
        if first == "NSObject" {
            return (nil, Array(inheritedItems.dropFirst()))
        }
        if allNames.contains(first) {
            let protos = inheritedItems.dropFirst().filter { $0 != "NSObject" }
            return (first, Array(protos))
        }
        return (nil, inheritedItems.filter { $0 != "NSObject" })
    }

    static func singletonInitLines(superclass: String?) -> [String] {
        guard let spec = spec(for: superclass) else { return [] }
        switch spec.initTemplate {
        case .minimal:
            return [
                "    private override init() {",
                "        super.init()",
                "    }",
            ]
        case .minimalCodable:
            return [
                "    private override init() {",
                "        super.init()",
                "    }",
                "    required init?(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        case .gestureRecognizer:
            return [
                "    private init() {",
                "        super.init(target: nil, action: nil)",
                "    }",
                "    required init?(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        case .viewFrame:
            return [
                "    private init() {",
                "        super.init(frame: .zero)",
                "    }",
                "    required init(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        case .tableViewCell:
            return [
                "    private init() {",
                "        super.init(style: .default, reuseIdentifier: nil)",
                "    }",
                "    required init(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        case .headerFooterView:
            return [
                "    private init() {",
                "        super.init(reuseIdentifier: nil)",
                "    }",
                "    required init(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        case .collectionView:
            return [
                "    private init() {",
                "        super.init(frame: .zero, collectionViewLayout: UICollectionViewFlowLayout())",
                "    }",
                "    required init(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        case .tableView:
            return [
                "    private init() {",
                "        super.init(frame: .zero, style: .plain)",
                "    }",
                "    required init(coder: NSCoder) {",
                "        fatalError(\"\")",
                "    }",
            ]
        }
    }

    /// Lines inside `init(_: KoKernel)` after kernel property assignment.
    static func instanceSuperCallLines(superclass: String?) -> [String] {
        guard let spec = spec(for: superclass) else { return [] }
        switch spec.initTemplate {
        case .minimal, .minimalCodable:
            return ["        super.init()"]
        case .gestureRecognizer:
            return ["        super.init(target: nil, action: nil)"]
        case .viewFrame:
            return ["        super.init(frame: .zero)"]
        case .tableViewCell:
            return ["        super.init(style: .default, reuseIdentifier: nil)"]
        case .headerFooterView:
            return ["        super.init(reuseIdentifier: nil)"]
        case .collectionView:
            return ["        super.init(frame: .zero, collectionViewLayout: UICollectionViewFlowLayout())"]
        case .tableView:
            return ["        super.init(frame: .zero, style: .plain)"]
        }
    }

    /// Extra `required init(coder:)` when superclass is UIView 系（instance 有 stored `KoKernel` 属性，不可走 storyboard）。
    static func instanceCoderInitBlock(superclass: String?) -> [String] {
        guard let spec = spec(for: superclass), spec.initTemplate != .minimal else { return [] }
        return [
            "",
            "    required init(coder: NSCoder) {",
            "        fatalError(\"\")",
            "    }",
        ]
    }
}
