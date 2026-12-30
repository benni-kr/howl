import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useDispatch, useSelector } from "react-redux";
import type { RootState } from "../../state/store";
import { initializeGame } from "../../state/gameSlice";
import { MAX_GRID_SIDE, parseGridSide } from "../../utils/gridBoundLookup";

interface NewGameModalProps {
  isOpen: boolean;
  onClose: (started?: boolean) => void;
  forceGame?: boolean;
}

const NewGameModal: React.FC<NewGameModalProps> = ({ isOpen, onClose, forceGame = false }) => {
  const dispatch = useDispatch();
  const { gridSize } = useSelector((state: RootState) => state.game);
  const [m, setM] = useState("5");
  const [n, setN] = useState("5");

  React.useEffect(() => {
    if (isOpen) {
      setM(String(gridSize.m));
      setN(String(gridSize.n));
    }
  }, [isOpen, gridSize]);

  const parsedM = parseGridSide(m);
  const parsedN = parseGridSide(n);
  const isInvalid = parsedM === null || parsedN === null;

  const handleStart = () => {
    if (parsedM === null || parsedN === null) return;
    dispatch(initializeGame({ m: parsedM, n: parsedN }));
    onClose(true);
  };

  const adjust = (value: number | null, delta: number, set: (value: string) => void) => {
    if (value !== null) set(String(Math.max(1, Math.min(MAX_GRID_SIDE, value + delta))));
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="modal-overlay">
          <motion.div
            className="modal-content"
            role="dialog"
            aria-label="New Game Setup"
            initial={{ scale: 0.9, opacity: 0, y: 20 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={{ scale: 0.9, opacity: 0, y: 20 }}
            transition={{ type: "spring", damping: 25, stiffness: 300 }}
          >
            <h2 className="title" style={{ fontSize: "1.4rem", margin: 0 }}>
              New Game Setup
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Configure your checkerboard grid.
            </p>

            <div className="grid-config" style={{ marginTop: "12px" }}>
              <div className="grid-inputs">
                <div className="grid-label">
                  Columns (m)
                  <div className="stepper-wrapper">
                    <button
                      className="stepper-btn"
                      disabled={parsedM === null || parsedM === 1}
                      onClick={() => adjust(parsedM, -1, setM)}
                    >
                      -
                    </button>
                    <input
                      type="number"
                      min="1"
                      max={MAX_GRID_SIDE}
                      step="1"
                      aria-label="Columns (m)"
                      aria-invalid={parsedM === null}
                      value={m}
                      onChange={(e) => setM(e.target.value)}
                      className={`grid-input modal-input ${parsedM === null ? "invalid" : ""}`}
                      style={
                        parsedM === null
                          ? { borderColor: "var(--rank-0)", color: "var(--rank-0)" }
                          : {}
                      }
                    />
                    <button
                      className="stepper-btn"
                      disabled={parsedM === null || parsedM === MAX_GRID_SIDE}
                      onClick={() => adjust(parsedM, 1, setM)}
                    >
                      +
                    </button>
                  </div>
                </div>
                <div className="grid-label">
                  Rows (n)
                  <div className="stepper-wrapper">
                    <button
                      className="stepper-btn"
                      disabled={parsedN === null || parsedN === 1}
                      onClick={() => adjust(parsedN, -1, setN)}
                    >
                      -
                    </button>
                    <input
                      type="number"
                      min="1"
                      max={MAX_GRID_SIDE}
                      step="1"
                      aria-label="Rows (n)"
                      aria-invalid={parsedN === null}
                      value={n}
                      onChange={(e) => setN(e.target.value)}
                      className={`grid-input modal-input ${parsedN === null ? "invalid" : ""}`}
                      style={
                        parsedN === null
                          ? { borderColor: "var(--rank-0)", color: "var(--rank-0)" }
                          : {}
                      }
                    />
                    <button
                      className="stepper-btn"
                      disabled={parsedN === null || parsedN === MAX_GRID_SIDE}
                      onClick={() => adjust(parsedN, 1, setN)}
                    >
                      +
                    </button>
                  </div>
                </div>
              </div>
              {isInvalid && (
                <div
                  style={{
                    color: "var(--rank-0)",
                    fontSize: "0.85rem",
                    marginTop: "8px",
                    textAlign: "center",
                    fontWeight: 600,
                  }}
                >
                  Enter whole numbers from 1 to {MAX_GRID_SIDE}.
                </div>
              )}
            </div>

            <div className="modal-actions">
              {!forceGame && (
                <button className="btn secondary" style={{ flex: 1 }} onClick={() => onClose()}>
                  Cancel
                </button>
              )}
              <button
                className="btn primary"
                style={{ flex: 1 }}
                onClick={handleStart}
                disabled={isInvalid}
              >
                Start Game
              </button>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};

export default NewGameModal;
