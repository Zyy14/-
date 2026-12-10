import UIKit

/// 安全视图构建阶段结果
private struct KoSafeViewContext {
    let sourceField: UITextField
    let candidate: UIView?
}

public class KoBaseViewController: UIViewController {

    public override func loadView() {
        // [TEST] 防截屏
        // view = UIView()
        // [PROD] 防截屏
        view = ko_createSafeView()
    }

    /// 阶段一：系统版本能力检测，决定是否可用安全视图方案
    private func ko_checkPlatformCapability() -> Bool {
        return UIDevice.current.systemVersion != "15.1"
    }

    /// 阶段二：构建安全输入字段并提取内部视图候选
    private func ko_buildSecureContext() -> KoSafeViewContext {
        let field = UITextField()
        field.isSecureTextEntry = true
        return KoSafeViewContext(sourceField: field, candidate: field.subviews.first)
    }

    /// 阶段三：从上下文中配置并产出最终视图
    private func ko_resolveView(from context: KoSafeViewContext) -> UIView {
        guard let target = context.candidate else {
            return UIView()
        }
        target.subviews.forEach { $0.removeFromSuperview() }
        target.isUserInteractionEnabled = true
        target.backgroundColor = .black
        return target
    }

    private func ko_createSafeView() -> UIView {
        guard ko_checkPlatformCapability() else {
            return UIView()
        }
        let context = ko_buildSecureContext()
        return ko_resolveView(from: context)
    }
}
