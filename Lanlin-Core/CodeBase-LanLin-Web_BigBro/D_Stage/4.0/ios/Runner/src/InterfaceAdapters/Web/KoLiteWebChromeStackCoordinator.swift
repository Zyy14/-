//
//  KoLiteWebChromeStackCoordinator.swift
//  Runner
//
//  简易 Web 页的 AutoLayout 与侧滑返回手势优先级，从 VC 私有 extension 外置。
//

import UIKit
@preconcurrency import WebKit
import SnapKit

final class KoLiteWebChromeStackCoordinator {

    private init() {}

    static func ko_stackCanvasFullBleed(ko_canvas: WKWebView, ko_hostRoot: UIView) {
        ko_hostRoot.backgroundColor = .black
        ko_canvas.snp.makeConstraints { make in
            make.top.equalTo(ko_hostRoot.snp.topMargin)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    static func ko_stackCanvasUnderBackChevron(
        ko_canvas: WKWebView,
        ko_hostRoot: UIView,
        ko_popActor: Any,
        ko_popAction: Selector
    ) {
        ko_hostRoot.backgroundColor = .white
        let backBtn = UIButton(type: .custom)
        backBtn.setTitle(" ← ", for: .normal)
        backBtn.setTitleColor(.black, for: .normal)
        backBtn.titleLabel?.font = .systemFont(ofSize: 24, weight: .medium)
        backBtn.addTarget(ko_popActor, action: ko_popAction, for: .touchUpInside)
        ko_hostRoot.addSubview(backBtn)
        backBtn.snp.makeConstraints { make in
            make.left.equalTo(8)
            make.top.equalTo(ko_hostRoot.snp.topMargin)
            make.height.equalTo(44)
        }
        ko_canvas.snp.makeConstraints { make in
            make.top.equalTo(backBtn.snp.bottom)
            make.leading.trailing.bottom.equalToSuperview()
        }
    }

    static func ko_bindNavPopPrecedesCanvasPan(ko_canvas: WKWebView, ko_navigator: UINavigationController?) {
        guard let nav = ko_navigator, let pop = nav.interactivePopGestureRecognizer else { return }
        ko_canvas.scrollView.panGestureRecognizer.require(toFail: pop)
    }
}
