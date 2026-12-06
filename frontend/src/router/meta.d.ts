import "vue-router";

declare module "vue-router" {
  interface RouteMeta {
    public?: boolean;
    coordinator?: boolean; // لمنسّق المادة وحده (M10.2): غيره يعود إلى الرئيسية
  }
}
