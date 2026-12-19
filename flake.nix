{
  description = "adhd-shoulder-tap-mcp: spoken attention taps for coding agents (speak CLI + MCP server)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});

      build = pkgs: { withKokoro }:
        let
          py = pkgs.python3Packages;

          # kokoro-onnx wants espeakng-loader (a wheel bundling its own espeak-ng).
          # On Nix, point it at nixpkgs' espeak-ng instead.
          espeakng-loader = py.buildPythonPackage {
            pname = "espeakng-loader";
            version = "0.2.4";
            format = "other";
            src = pkgs.writeTextDir "espeakng_loader/__init__.py" ''
              def get_library_path():
                  return "${pkgs.espeak-ng}/lib/libespeak-ng${pkgs.stdenv.hostPlatform.extensions.sharedLibrary}"
              def get_data_path():
                  return "${pkgs.espeak-ng}/share/espeak-ng-data"
              def make_library_available():
                  pass
            '';
            installPhase = ''
              mkdir -p $out/${py.python.sitePackages}
              cp -r espeakng_loader $out/${py.python.sitePackages}/
            '';
          };

          kokoro-onnx = py.buildPythonPackage {
            pname = "kokoro-onnx";
            version = "0.6.1";
            format = "wheel";
            src = pkgs.fetchurl {
              url = "https://files.pythonhosted.org/packages/60/e1/a27e5a70a525a5ee1fd5357596f07b724d02ff317f134e86cb6e3d9db968/kokoro_onnx-0.6.1-py3-none-any.whl";
              sha256 = "50c8de4950d601df41428ee5462a48c8a78bef441bf671f2492e070ef44d8a32";
            };
            dependencies = [ espeakng-loader py.numpy py.onnxruntime py.phonemizer py.colorlog ];
            dontCheckRuntimeDeps = true;   # nixpkgs phonemizer/onnxruntime versions differ slightly from the pins
          };

          audioPath = pkgs.lib.makeBinPath (pkgs.lib.optionals pkgs.stdenv.isLinux [ pkgs.pipewire pkgs.pulseaudio pkgs.espeak-ng ]);
        in
        py.buildPythonApplication {
          pname = "agent-speak";
          version = "0.1.0";
          pyproject = true;
          src = self;
          build-system = [ py.hatchling ];
          dependencies = pkgs.lib.optionals withKokoro [ kokoro-onnx py.numpy ];
          nativeCheckInputs = [ py.pytestCheckHook pkgs.git ];
          preCheck = "export HOME=$TMPDIR";
          # players + OS voice on PATH; libraries come from Nix, so skip the nix-ld re-exec
          makeWrapperArgs = [ "--suffix" "PATH" ":" audioPath "--set" "SPEAK_LD_FIXED" "1" ];
          meta = {
            description = "Short spoken alerts from coding agents, only when it matters";
            mainProgram = "speak";
            license = pkgs.lib.licenses.mit;
          };
        };
    in
    {
      packages = forAll (pkgs: rec {
        speak = build pkgs { withKokoro = true; };
        speak-minimal = build pkgs { withKokoro = false; };   # OS voice / notify / bell only
        default = speak;
      });

      apps = forAll (pkgs: {
        default = { type = "app"; program = "${self.packages.${pkgs.system}.speak}/bin/speak"; };
      });

      devShells = forAll (pkgs: {
        default = pkgs.mkShell { packages = [ pkgs.uv pkgs.python3 ]; };
      });
    };
}
