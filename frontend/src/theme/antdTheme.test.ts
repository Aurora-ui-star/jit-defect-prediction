import { describe, expect, it } from "vitest";

import { createAntdTheme } from "./antdTheme";
import { MATERIAL_DARK, MATERIAL_LIGHT } from "./tokens";

describe("createAntdTheme", () => {
  it("把浅色 Material 角色色映射到 Ant Design", () => {
    const theme = createAntdTheme("light");

    expect(theme.token?.colorPrimary).toBe(MATERIAL_LIGHT.primary);
    expect(theme.token?.colorBgLayout).toBe(MATERIAL_LIGHT.surface);
    expect(theme.token?.colorBgContainer).toBe(MATERIAL_LIGHT.surfaceContainerLowest);
    expect(theme.token?.colorBorder).toBe(MATERIAL_LIGHT.outlineVariant);
    expect(theme.components?.Button?.borderRadius).toBe(999);
    expect(theme.components?.Table?.headerBg).toBe(MATERIAL_LIGHT.surfaceContainerLow);
  });

  it("夜间模式使用更亮的表面层级与对应 on-color", () => {
    const theme = createAntdTheme("dark");

    expect(theme.token?.colorPrimary).toBe(MATERIAL_DARK.primary);
    expect(theme.token?.colorBgLayout).toBe(MATERIAL_DARK.surface);
    expect(theme.token?.colorBgContainer).toBe(MATERIAL_DARK.surfaceContainerLowest);
    expect(theme.token?.colorText).toBe(MATERIAL_DARK.onSurface);
    expect(theme.components?.Table?.rowHoverBg).toBe(MATERIAL_DARK.primaryState);
    expect(theme.components?.Select?.optionSelectedColor).toBe(
      MATERIAL_DARK.onPrimaryContainer,
    );
  });
});
