import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ErrorState, FreshnessIndicator, MetricReadout } from "@/components/ui";

describe("trust and accessibility primitives", () => {
  it("does not describe unknown health as fresh", () => {
    render(<FreshnessIndicator freshness={null} />);
    expect(screen.getByText("Freshness unknown")).toBeInTheDocument();
    expect(screen.queryByText(/^Fresh$/)).not.toBeInTheDocument();
  });

  it("exposes metric provenance through a named disclosure", () => {
    render(
      <MetricReadout
        metric={{
          label: "Recent velocity",
          value: "1.2K/h",
          provenance: {
            source: "GNN Editorial Intelligence Derived Metric",
            definition: "Observed view change divided by elapsed hours.",
            observation_window: "Last 60 minutes",
            sample_size: 2,
            limitation: "One collection interval was delayed."
          }
        }}
      />
    );
    expect(
      screen.getByLabelText("Show methodology for Recent velocity")
    ).toBeInTheDocument();
    expect(screen.getByText("GNN Editorial Intelligence Derived Metric")).toBeInTheDocument();
  });

  it("offers a sign-in path for unauthenticated responses", () => {
    render(<ErrorState status={401} message="Authentication is required." />);
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/login"
    );
  });
});
