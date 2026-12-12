import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown } from "./Markdown";

describe("Markdown", () => {
  it("renders bold, lists and code", () => {
    const { container } = render(
      <Markdown
        text={"**Plan:**\n\n- Research paper\n- Deep learning\n\n1. First\n2. Second\n\nUse `focus mode`."}
      />,
    );

    expect(screen.getByText("Plan:").tagName).toBe("STRONG");
    expect(container.querySelectorAll("ul li")).toHaveLength(2);
    expect(container.querySelectorAll("ol li")).toHaveLength(2);
    expect(screen.getByText("focus mode").tagName).toBe("CODE");
  });

  it("never renders raw HTML from the model", () => {
    const { container } = render(<Markdown text={'<img src=x onerror="alert(1)"> <b>hi</b>'} />);

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain("<img src=x");
  });

  it("renders an unfinished code block while streaming", () => {
    const { container } = render(<Markdown text={"```\nprint('hi')"} />);
    expect(container.querySelector("pre code")?.textContent).toBe("print('hi')");
  });
});
