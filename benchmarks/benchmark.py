"""Reproducible, standard-library benchmarks for AquaTrace data structures."""

import platform
import statistics
import sys
import time
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from app.ds.graph import Graph
from app.ds.queue import Queue


def _median_milliseconds(operation, repeats=3):
    samples = []
    for _ in range(repeats):
        started = time.perf_counter()
        operation()
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.median(samples)


def _queue_cycle_with_linked_queue(item_count):
    queue = Queue()
    for value in range(item_count):
        queue.enqueue(value)
    for expected in range(item_count):
        if queue.dequeue() != expected:
            raise RuntimeError("Queue tidak mengembalikan urutan FIFO.")


def _queue_cycle_with_list_baseline(item_count):
    values = []
    for value in range(item_count):
        values.append(value)
    for expected in range(item_count):
        # Deliberate O(n) comparison baseline; list.pop(0) is not app runtime code.
        if values.pop(0) != expected:
            raise RuntimeError("Baseline list tidak mengembalikan urutan FIFO.")


def _binary_tree_graph(node_count):
    graph = Graph()
    for node in range(node_count):
        graph.add_node(node)
    for child in range(1, node_count):
        parent = (child - 1) // 2
        graph.add_edge(parent, child, 1 + child % 7)
    return graph


def benchmark_queue(item_count=30_000):
    queue_ms = _median_milliseconds(
        lambda: _queue_cycle_with_linked_queue(item_count)
    )
    list_ms = _median_milliseconds(
        lambda: _queue_cycle_with_list_baseline(item_count)
    )
    print(
        f"Queue cycle: {item_count} enqueue + {item_count} dequeue "
        f"({item_count * 2} operations)"
    )
    print(f"  manual linked Queue median: {queue_ms:.3f} ms")
    print(f"  list append + pop(0) median: {list_ms:.3f} ms")


def benchmark_graphs(node_counts=(100, 1000, 5000)):
    print("Graph traversal timings (construction excluded; median of 3 runs)")
    print("nodes,edges,dfs_ms,dijkstra_ms")
    for node_count in node_counts:
        graph = _binary_tree_graph(node_count)
        edge_count = node_count - 1

        def run_dfs():
            if len(graph.dfs(0)) != node_count:
                raise RuntimeError("DFS tidak mengunjungi seluruh node.")

        def run_dijkstra():
            distances, _ = graph.dijkstra(0)
            if len(distances) != node_count:
                raise RuntimeError("Dijkstra tidak menghasilkan jarak tiap node.")

        dfs_ms = _median_milliseconds(run_dfs)
        dijkstra_ms = _median_milliseconds(run_dijkstra)
        print(
            f"{node_count},{edge_count},{dfs_ms:.3f},{dijkstra_ms:.3f}"
        )


def main():
    print(f"Python {platform.python_version()} on {platform.system()}")
    benchmark_queue()
    benchmark_graphs()


if __name__ == "__main__":
    main()
