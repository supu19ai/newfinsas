"""
Sprint 4 -- Task 4.3
PPO RL Meta-Agent for Strategy Weight Adaptation.

Adjusts allocation weights between SMA50x200 and BBands-MeanRevert strategies
based on market regime and recent trade performance using PPO (or manual REINFORCE
fallback when stable-baselines3 is unavailable).

State  : 8-dim observation (regime one-hot x4, sma_sharpe, bbands_sharpe, drawdown x1)
Action : 2-dim continuous [w_sma, w_bbands], softmax-normalised to sum=1
Reward : sum(pnl_net) over last N=5 closed trades; penalty -0.1 if max_drawdown > 5%

External deps (all conditional):
  stable_baselines3, gymnasium/gym, redis, psycopg2
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s -- %(message)s",
)
log = logging.getLogger("rl_meta_agent")

# ---------------------------------------------------------------------------
# Optional imports
# ---------------------------------------------------------------------------
try:
    import redis as redis_lib  # type: ignore
    _HAS_REDIS = True
except ImportError:
    _HAS_REDIS = False
    log.warning("redis-py not installed; using in-memory stub")

try:
    import psycopg2  # type: ignore
    _HAS_PG = True
except ImportError:
    _HAS_PG = False
    log.warning("psycopg2 not installed; PG reads will return empty data")

try:
    from confluent_kafka import Consumer, KafkaException  # type: ignore
    _HAS_KAFKA = True
except ImportError:
    _HAS_KAFKA = False
    log.warning("confluent-kafka not installed; regime will default to Bull-Quiet")

try:
    import gymnasium as gym  # type: ignore
    from gymnasium import spaces  # type: ignore
    _GYM_MODULE = "gymnasium"
except ImportError:
    try:
        import gym  # type: ignore  # noqa: F811
        from gym import spaces  # type: ignore  # noqa: F811
        _GYM_MODULE = "gym"
    except ImportError:
        gym = None  # type: ignore
        spaces = None  # type: ignore
        _GYM_MODULE = None

try:
    from stable_baselines3 import PPO  # type: ignore
    from stable_baselines3.common.env_checker import check_env  # type: ignore
    _HAS_SB3 = True
except ImportError:
    _HAS_SB3 = False
    log.warning("stable-baselines3 not installed; using manual REINFORCE fallback")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
REGIMES = ["Bull-Quiet", "Bull-Volatile", "Bear-Quiet", "Bear-Volatile"]
REGIME_INDEX = {r: i for i, r in enumerate(REGIMES)}
OBS_DIM = 8
ACT_DIM = 2
SHARPE_WINDOW = 20
REWARD_WINDOW = 5
DRAWDOWN_PENALTY_THRESHOLD = 0.05
DRAWDOWN_PENALTY = -0.1
CHECKPOINT_PATH = os.path.join("data", "rl_checkpoints", "ppo_meta_agent.zip")

REDIS_CFG = dict(host="localhost", port=6379, db=0)
PG_DSN = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"
KAFKA_TOPIC = "market-regimes"
KAFKA_CFG = {
    "bootstrap.servers": "localhost:9092",
    "group.id": "rl-meta-agent",
    "auto.offset.reset": "latest",
}

# ---------------------------------------------------------------------------
# Thin stubs used in --test mode (or when deps unavailable)
# ---------------------------------------------------------------------------

class _InMemoryRedis:
    """Minimal Redis stub backed by a plain dict."""

    def __init__(self) -> None:
        self._store: Dict[str, str] = {}

    def get(self, key: str) -> Optional[bytes]:
        v = self._store.get(key)
        return v.encode() if v is not None else None

    def set(self, key: str, value: str) -> None:
        self._store[key] = value

    def ping(self) -> bool:
        return True


_MOCK_REDIS: Optional[_InMemoryRedis] = None


def _get_redis(mock: bool = False):
    """Return a Redis client (real or in-memory stub)."""
    global _MOCK_REDIS
    if mock:
        if _MOCK_REDIS is None:
            _MOCK_REDIS = _InMemoryRedis()
        return _MOCK_REDIS
    if not _HAS_REDIS:
        if _MOCK_REDIS is None:
            _MOCK_REDIS = _InMemoryRedis()
        return _MOCK_REDIS
    try:
        client = redis_lib.Redis(**REDIS_CFG, socket_connect_timeout=2)
        client.ping()
        return client
    except Exception as exc:
        log.warning("Redis connection failed (%s); using in-memory stub", exc)
        if _MOCK_REDIS is None:
            _MOCK_REDIS = _InMemoryRedis()
        return _MOCK_REDIS


# ---------------------------------------------------------------------------
# Data-access helpers
# ---------------------------------------------------------------------------

def _fetch_closed_trades(limit: int = 50, mock: bool = False) -> List[Dict[str, Any]]:
    """Return recent closed trades from PostgreSQL, newest first."""
    if mock or not _HAS_PG:
        return []
    try:
        conn = psycopg2.connect(PG_DSN, connect_timeout=3)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT strategy_id, pnl_net, closed_at
            FROM trades
            WHERE status = 'closed'
            ORDER BY closed_at DESC
            LIMIT %s
            """,
            (limit,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [
            {"strategy_id": r[0], "pnl_net": float(r[1]), "closed_at": r[2]}
            for r in rows
        ]
    except Exception as exc:
        log.warning("PG fetch failed: %s", exc)
        return []


def _fetch_regime(mock: bool = False) -> str:
    """Read the latest market regime from Kafka (or fall back to 'Bull-Quiet')."""
    if mock or not _HAS_KAFKA:
        return "Bull-Quiet"
    try:
        consumer = Consumer(KAFKA_CFG)
        consumer.subscribe([KAFKA_TOPIC])
        msg = consumer.poll(timeout=2.0)
        consumer.close()
        if msg is None or msg.error():
            return "Bull-Quiet"
        payload = json.loads(msg.value().decode())
        regime = payload.get("regime", "Bull-Quiet")
        return regime if regime in REGIME_INDEX else "Bull-Quiet"
    except Exception as exc:
        log.warning("Kafka fetch failed: %s", exc)
        return "Bull-Quiet"


def _fetch_registry(redis_client, mock: bool = False) -> Dict[str, Any]:
    """Read strategy registry from Redis."""
    try:
        raw = redis_client.get("strategy_registry")
        if raw:
            return json.loads(raw.decode() if isinstance(raw, bytes) else raw)
    except Exception as exc:
        log.warning("Registry fetch failed: %s", exc)
    return {}


# ---------------------------------------------------------------------------
# Sharpe calculation
# ---------------------------------------------------------------------------

def _compute_sharpe(pnls: List[float], window: int = SHARPE_WINDOW) -> float:
    """Rolling Sharpe over last `window` PnL values, clipped to [-3, 3]."""
    pnls = pnls[-window:]
    if len(pnls) < 2:
        return 0.0
    arr = np.array(pnls, dtype=np.float64)
    std = arr.std()
    if std < 1e-9:
        return 0.0
    sharpe = arr.mean() / std * np.sqrt(len(arr))
    return float(np.clip(sharpe, -3.0, 3.0))


def _softmax(x: np.ndarray) -> np.ndarray:
    """Numerically stable softmax."""
    e = np.exp(x - x.max())
    return e / e.sum()


# ---------------------------------------------------------------------------
# StrategyEnv -- gymnasium/gym-compatible environment
# ---------------------------------------------------------------------------

def _make_base_env_class():
    """Factory so we can derive from gym.Env only when gym is available."""
    if gym is not None:
        BaseClass = gym.Env
    else:
        BaseClass = object  # type: ignore

    class StrategyEnv(BaseClass):  # type: ignore
        """
        Custom Gym environment for strategy weight adaptation.

        Observation (8-dim float32):
          [0:4]  regime one-hot  (Bull-Quiet, Bull-Volatile, Bear-Quiet, Bear-Volatile)
          [4]    sma_sharpe      normalised to [-3, 3]
          [5]    bbands_sharpe   normalised to [-3, 3]
          [6]    portfolio_drawdown  [0, 1]
          [7]    padding zero    (reserved)

        Action (2-dim float32, softmax-normalised):
          [0] w_sma    -- weight for SMA50x200
          [1] w_bbands -- weight for BBands-MeanRevert
        """

        metadata = {"render_modes": []}

        def __init__(self, mock: bool = False, seed: int = 42) -> None:
            super().__init__()
            self.mock = mock
            self._rng = np.random.default_rng(seed)
            self._redis = _get_redis(mock=mock)

            if spaces is not None:
                self.observation_space = spaces.Box(
                    low=np.array([-1, -1, -1, -1, -3.0, -3.0, 0.0, 0.0], dtype=np.float32),
                    high=np.array([1, 1, 1, 1, 3.0, 3.0, 1.0, 0.0], dtype=np.float32),
                    shape=(OBS_DIM,),
                    dtype=np.float32,
                )
                self.action_space = spaces.Box(
                    low=0.0,
                    high=1.0,
                    shape=(ACT_DIM,),
                    dtype=np.float32,
                )
            else:
                # Minimal stand-ins so the class works without gym
                self.observation_space = _SimpleBox((OBS_DIM,), np.float32)
                self.action_space = _SimpleBox((ACT_DIM,), np.float32)

            # In-episode state
            self._last_trades: List[Dict[str, Any]] = []
            self._episode_steps = 0
            self._max_steps = 50
            self._last_equity = 1.0
            self._peak_equity = 1.0

            # Mock trade bank for --test mode
            if mock:
                self._mock_trades = self._generate_mock_trades()

        def _generate_mock_trades(self) -> List[Dict[str, Any]]:
            """Generate synthetic trade history for test/fallback scenarios."""
            trades = []
            for i in range(60):
                strategy = "SMA50x200" if i % 2 == 0 else "BBands-MeanRevert"
                pnl = float(self._rng.normal(10, 50))
                trades.append({"strategy_id": strategy, "pnl_net": pnl, "closed_at": None})
            return trades

        def _get_obs(self) -> np.ndarray:
            """Build observation vector from live or mocked data sources."""
            # --- regime ---
            regime = _fetch_regime(mock=self.mock)
            regime_oh = np.zeros(4, dtype=np.float32)
            idx = REGIME_INDEX.get(regime, 0)
            regime_oh[idx] = 1.0

            # --- trades ---
            if self.mock:
                trades = self._mock_trades
            else:
                trades = _fetch_closed_trades(limit=50, mock=False)
                if not trades:
                    trades = self._generate_mock_trades() if hasattr(self, "_mock_trades") else []

            sma_pnls = [t["pnl_net"] for t in trades if "SMA50x200" in str(t.get("strategy_id", ""))]
            bb_pnls = [t["pnl_net"] for t in trades if "BBands" in str(t.get("strategy_id", ""))]

            sma_sharpe = _compute_sharpe(sma_pnls)
            bb_sharpe = _compute_sharpe(bb_pnls)

            # --- drawdown ---
            recent_pnls = [t["pnl_net"] for t in trades[:20]]
            if recent_pnls:
                cumret = np.cumsum(recent_pnls)
                peak = np.maximum.accumulate(cumret)
                dd = float(np.max((peak - cumret) / (np.abs(peak) + 1e-9)))
                drawdown = float(np.clip(dd, 0.0, 1.0))
            else:
                drawdown = 0.0

            obs = np.array(
                [*regime_oh, sma_sharpe / 3.0, bb_sharpe / 3.0, drawdown, 0.0],
                dtype=np.float32,
            )
            return obs

        def _compute_reward(self, action: np.ndarray) -> Tuple[float, Dict[str, Any]]:
            """Sum pnl_net over last REWARD_WINDOW trades; apply drawdown penalty."""
            if self.mock:
                trades = self._mock_trades
            else:
                trades = _fetch_closed_trades(limit=REWARD_WINDOW + 10, mock=False)

            recent = trades[:REWARD_WINDOW]
            pnl_sum = sum(t["pnl_net"] for t in recent)

            # Max drawdown in window
            pnls = [t["pnl_net"] for t in recent]
            penalty = 0.0
            if pnls:
                cumret = np.cumsum(pnls)
                peak = np.maximum.accumulate(cumret)
                dd = float(np.max((peak - cumret) / (np.abs(peak) + 1e-9)))
                if dd > DRAWDOWN_PENALTY_THRESHOLD:
                    penalty = DRAWDOWN_PENALTY

            reward = float(pnl_sum) + penalty
            info = {"pnl_sum": pnl_sum, "drawdown_penalty": penalty, "n_trades": len(recent)}
            return reward, info

        def reset(self, *, seed: Optional[int] = None, options: Optional[Dict] = None):
            if seed is not None:
                self._rng = np.random.default_rng(seed)
            self._episode_steps = 0
            obs = self._get_obs()
            if _GYM_MODULE == "gymnasium":
                return obs, {}
            return obs

        def step(self, action: np.ndarray):
            action = np.array(action, dtype=np.float32).clip(0.0, 1.0)
            weights = _softmax(action)

            obs = self._get_obs()
            reward, info = self._compute_reward(action)
            self._episode_steps += 1
            done = self._episode_steps >= self._max_steps
            truncated = False
            info["weights"] = weights.tolist()

            if _GYM_MODULE == "gymnasium":
                return obs, reward, done, truncated, info
            return obs, reward, done, info

        def render(self):
            pass

        def close(self):
            pass

    return StrategyEnv


class _SimpleBox:
    """Minimal Box replacement when gym is not available."""

    def __init__(self, shape: Tuple[int, ...], dtype) -> None:
        self.shape = shape
        self.dtype = dtype
        self.low = np.zeros(shape, dtype=dtype)
        self.high = np.ones(shape, dtype=dtype)
        self.n = shape[0] if len(shape) == 1 else None

    def sample(self) -> np.ndarray:
        return np.random.uniform(0, 1, size=self.shape).astype(self.dtype)


StrategyEnv = _make_base_env_class()


# ---------------------------------------------------------------------------
# Manual REINFORCE fallback
# ---------------------------------------------------------------------------

class _ManualPolicy:
    """
    Simple linear policy: action_logits = theta @ obs
    Weights updated with a vanilla policy-gradient (REINFORCE) + Adam.
    """

    def __init__(self, obs_dim: int = OBS_DIM, act_dim: int = ACT_DIM, lr: float = 1e-3) -> None:
        self.theta = np.zeros((act_dim, obs_dim), dtype=np.float64)
        self.lr = lr
        # Adam state
        self.m = np.zeros_like(self.theta)
        self.v = np.zeros_like(self.theta)
        self.t = 0
        self.beta1, self.beta2, self.eps = 0.9, 0.999, 1e-8

    def predict(self, obs: np.ndarray) -> np.ndarray:
        logits = self.theta @ obs.astype(np.float64)
        return _softmax(logits).astype(np.float32)

    def _adam_step(self, grad: np.ndarray) -> None:
        self.t += 1
        self.m = self.beta1 * self.m + (1 - self.beta1) * grad
        self.v = self.beta2 * self.v + (1 - self.beta2) * grad ** 2
        m_hat = self.m / (1 - self.beta1 ** self.t)
        v_hat = self.v / (1 - self.beta2 ** self.t)
        self.theta += self.lr * m_hat / (np.sqrt(v_hat) + self.eps)

    def update(self, obs: np.ndarray, action: np.ndarray, reward: float) -> None:
        """Single REINFORCE gradient step."""
        obs = obs.astype(np.float64)
        logits = self.theta @ obs
        probs = _softmax(logits)
        # Score function gradient: d/d_theta log pi * R
        # For softmax: grad = R * (action_prob - probs) * outer with obs
        advantage = float(reward)
        grad = np.outer(action.astype(np.float64) - probs, obs) * advantage
        self._adam_step(grad)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        np.save(path, self.theta)
        log.info("Manual policy saved to %s", path)

    def load(self, path: str) -> None:
        self.theta = np.load(path)
        log.info("Manual policy loaded from %s", path)


_MANUAL_CHECKPOINT = os.path.join("data", "rl_checkpoints", "manual_policy_theta.npy")


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

def train(timesteps: int = 10_000, mock: bool = False) -> None:
    """Train the meta-agent and save a checkpoint."""
    os.makedirs(os.path.dirname(CHECKPOINT_PATH), exist_ok=True)
    env = StrategyEnv(mock=mock)

    if _HAS_SB3 and gym is not None:
        log.info("Training with stable-baselines3 PPO for %d timesteps ...", timesteps)
        try:
            check_env(env, warn=True)
        except Exception as exc:
            log.warning("check_env warning: %s", exc)
        model = PPO(
            "MlpPolicy",
            env,
            verbose=1,
            n_steps=256,
            batch_size=64,
            n_epochs=4,
            learning_rate=3e-4,
            gamma=0.99,
            gae_lambda=0.95,
            clip_range=0.2,
            ent_coef=0.01,
        )
        model.learn(total_timesteps=timesteps)
        model.save(CHECKPOINT_PATH)
        log.info("PPO checkpoint saved -> %s", CHECKPOINT_PATH)
    else:
        log.info("Falling back to manual REINFORCE for %d timesteps ...", timesteps)
        policy = _ManualPolicy()
        n_episodes = max(1, timesteps // 50)
        n_steps = 50

        for ep in range(n_episodes):
            obs = env.reset()
            if isinstance(obs, tuple):  # gymnasium returns (obs, info)
                obs = obs[0]
            ep_reward = 0.0
            for _ in range(n_steps):
                action = policy.predict(obs)
                step_result = env.step(action)
                if len(step_result) == 5:
                    next_obs, reward, done, truncated, _info = step_result
                else:
                    next_obs, reward, done, _info = step_result
                    truncated = done

                policy.update(obs, action, reward)
                ep_reward += reward
                obs = next_obs
                if done or truncated:
                    break

            if ep % max(1, n_episodes // 10) == 0:
                log.info("Episode %d/%d  total_reward=%.2f", ep + 1, n_episodes, ep_reward)

        policy.save(_MANUAL_CHECKPOINT)
        log.info("Manual policy checkpoint saved -> %s", _MANUAL_CHECKPOINT)


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------

def infer(obs: Optional[np.ndarray] = None, mock: bool = False) -> Dict[str, float]:
    """
    Load checkpoint, predict weights, write to Redis.

    Returns {"SMA50x200": w1, "BBands-MeanRevert": w2}.
    """
    env = StrategyEnv(mock=mock)
    redis_client = _get_redis(mock=mock)

    if obs is None:
        obs = env._get_obs()

    if _HAS_SB3 and os.path.exists(CHECKPOINT_PATH + ".zip") or os.path.exists(CHECKPOINT_PATH):
        try:
            # SB3 appends .zip automatically
            load_path = CHECKPOINT_PATH if os.path.exists(CHECKPOINT_PATH) else CHECKPOINT_PATH
            model = PPO.load(load_path)
            action, _ = model.predict(obs, deterministic=True)
        except Exception as exc:
            log.warning("PPO load failed (%s); falling back to manual policy", exc)
            action = _infer_manual(obs)
    elif os.path.exists(_MANUAL_CHECKPOINT):
        action = _infer_manual(obs)
    else:
        log.warning("No checkpoint found; using uniform weights")
        action = np.array([0.5, 0.5], dtype=np.float32)

    weights = _softmax(np.array(action, dtype=np.float64))
    result = {
        "SMA50x200": float(weights[0]),
        "BBands-MeanRevert": float(weights[1]),
    }
    redis_client.set("strategy_weights", json.dumps(result))
    log.info("strategy_weights written to Redis: %s", result)
    return result


def _infer_manual(obs: np.ndarray) -> np.ndarray:
    """Load the manual REINFORCE policy and return an action."""
    policy = _ManualPolicy()
    if os.path.exists(_MANUAL_CHECKPOINT):
        policy.load(_MANUAL_CHECKPOINT)
    return policy.predict(obs)


# ---------------------------------------------------------------------------
# Self-tests
# ---------------------------------------------------------------------------

def _run_tests() -> None:
    """
    Test 1: StrategyEnv instantiates and reset() returns obs shape (8,)
    Test 2: step() with random action returns valid obs, scalar reward
    Test 3: softmax normalization -- weights sum to 1.0
    Test 4: Manual fallback policy gradient runs 10 steps without error
    """
    global _MOCK_REDIS
    _MOCK_REDIS = _InMemoryRedis()  # force mock Redis

    failures: List[str] = []

    # --- Test 1 ---
    try:
        env = StrategyEnv(mock=True, seed=0)
        result = env.reset()
        obs = result[0] if isinstance(result, tuple) else result
        assert obs.shape == (OBS_DIM,), f"Expected shape ({OBS_DIM},), got {obs.shape}"
        assert obs.dtype == np.float32, f"Expected float32, got {obs.dtype}"
        print(f"[PASS] Test 1: StrategyEnv reset() obs shape {obs.shape}")
    except Exception as exc:
        failures.append(f"Test 1 FAIL: {exc}")
        print(f"[FAIL] Test 1: {exc}")

    # --- Test 2 ---
    try:
        env = StrategyEnv(mock=True, seed=1)
        env.reset()
        rng = np.random.default_rng(42)
        action = rng.uniform(0, 1, size=(ACT_DIM,)).astype(np.float32)
        step_result = env.step(action)
        if len(step_result) == 5:
            obs2, reward, done, truncated, info = step_result
        else:
            obs2, reward, done, info = step_result
        assert obs2.shape == (OBS_DIM,), f"obs shape wrong: {obs2.shape}"
        assert isinstance(reward, (int, float, np.floating)), f"reward not scalar: {type(reward)}"
        print(f"[PASS] Test 2: step() -> obs {obs2.shape}, reward={reward:.4f}, done={done}")
    except Exception as exc:
        failures.append(f"Test 2 FAIL: {exc}")
        print(f"[FAIL] Test 2: {exc}")

    # --- Test 3 ---
    try:
        for trial in range(100):
            rng = np.random.default_rng(trial)
            x = rng.uniform(-5, 5, size=(ACT_DIM,))
            w = _softmax(x)
            total = w.sum()
            assert abs(total - 1.0) < 1e-6, f"weights sum={total} != 1.0 (trial {trial})"
        print("[PASS] Test 3: softmax normalization -- 100 random trials all sum to 1.0")
    except Exception as exc:
        failures.append(f"Test 3 FAIL: {exc}")
        print(f"[FAIL] Test 3: {exc}")

    # --- Test 4 ---
    try:
        policy = _ManualPolicy(obs_dim=OBS_DIM, act_dim=ACT_DIM, lr=1e-3)
        env4 = StrategyEnv(mock=True, seed=2)
        result = env4.reset()
        obs4 = result[0] if isinstance(result, tuple) else result
        for step_i in range(10):
            action4 = policy.predict(obs4)
            assert action4.shape == (ACT_DIM,), f"policy output shape wrong: {action4.shape}"
            step_result = env4.step(action4)
            if len(step_result) == 5:
                obs4, reward4, done4, _truncated, _info = step_result
            else:
                obs4, reward4, done4, _info = step_result
            policy.update(obs4, action4, reward4)
            if done4:
                result = env4.reset()
                obs4 = result[0] if isinstance(result, tuple) else result
        print("[PASS] Test 4: Manual REINFORCE -- 10 steps completed without error")
    except Exception as exc:
        failures.append(f"Test 4 FAIL: {exc}")
        print(f"[FAIL] Test 4: {exc}")

    # --- Summary ---
    print()
    if failures:
        print(f"RESULT: {len(failures)}/4 test(s) FAILED")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print("RESULT: 4/4 tests PASSED")


# ---------------------------------------------------------------------------
# CLI entry-point
# ---------------------------------------------------------------------------

def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="PPO RL Meta-Agent for Strategy Weight Adaptation (Sprint 4 / Task 4.3)"
    )
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--train", action="store_true", help="Run PPO/REINFORCE training")
    mode.add_argument("--infer", action="store_true", help="Run single inference & update Redis")
    mode.add_argument("--test", action="store_true", help="Run self-tests (no network calls)")
    p.add_argument(
        "--timesteps",
        type=int,
        default=10_000,
        help="Training timesteps (default: 10 000)",
    )
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> None:
    args = _parse_args(argv)

    if args.test:
        _run_tests()
    elif args.train:
        train(timesteps=args.timesteps)
    elif args.infer:
        result = infer()
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
