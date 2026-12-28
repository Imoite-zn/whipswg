import 'dart:js_interop';
import 'dart:js_interop_unsafe';

/// In a browser the 3D viewer is part of our own page, so we call it directly.
void runPageScript(String code) =>
    globalContext.callMethod<JSAny?>('eval'.toJS, code.toJS);
