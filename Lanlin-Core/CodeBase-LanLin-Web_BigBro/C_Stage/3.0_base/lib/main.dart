import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// 获取邀请码
String inviteCode = '';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  try {
    inviteCode = await (MethodChannel('app')).invokeMethod("inviteCode");
  } catch (e) {}

  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      home: Container(),
    );
  }
}
