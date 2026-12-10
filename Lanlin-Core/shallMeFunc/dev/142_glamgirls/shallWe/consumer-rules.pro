# Moshi 按「模型类名 + JsonAdapter」做 Class.forName，再反射调用构造器。
# 保住生成类的类名和构造器，避免混淆后找不到。
-keep class **.*JsonAdapter {
    <init>(...);
}
