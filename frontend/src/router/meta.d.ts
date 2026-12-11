import "vue-router";

declare module "vue-router" {
  interface RouteMeta {
    public?: boolean;
    bare?: boolean; // الصفحة وحدها بلا شريط ولا تبويب ولا تذييل (وضع الحصة)
    coordinator?: boolean; // لمنسّق المادة وحده (M10.2): غيره يعود إلى الرئيسية
  }
}
