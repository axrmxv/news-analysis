"""Алгоритм кластеризации векторов.

AgglomerativeCosine — агломеративная кластеризация по косинусной близости через
порог (single-linkage = компоненты связности графа «близость >= threshold»).

Почему так в PoC:
- прозрачно и детерминированно (нет случайной инициализации, как у k-means);
- не требует задавать число кластеров заранее (в отличие от k-means);
- O(n^2) на группу по компании — а группы малы, поэтому дёшево.

Компромисс single-linkage — «эффект цепочки» (A~B, B~C => A,B,C вместе, хотя A!~C).
При высоком пороге (~0.72) для near-duplicate риск мал. В production —
AgglomerativeClustering(average linkage) или HDBSCAN на нормальных эмбеддингах;
интерфейс ClusterAlgorithm это допускает без изменения сервиса.
"""

from __future__ import annotations


def _cosine(a: list[float], b: list[float]) -> float:
    # Векторы уже L2-нормированы эмбеддером -> косинус == скалярное произведение.
    return sum(x * y for x, y in zip(a, b))


class AgglomerativeCosine:
    """Порог-кластеризация через объединение в компоненты связности (union-find)."""

    def cluster(self, vectors: list[list[float]], threshold: float) -> list[int]:
        n = len(vectors)
        if n == 0:
            return []
        if n == 1:
            return [0]

        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)  # детерминированный корень

        for i in range(n):
            for j in range(i + 1, n):
                if _cosine(vectors[i], vectors[j]) >= threshold:
                    union(i, j)

        # Перенумеровать корни в метки 0..k-1 в порядке появления (стабильно).
        label_of: dict[int, int] = {}
        labels: list[int] = []
        for i in range(n):
            root = find(i)
            if root not in label_of:
                label_of[root] = len(label_of)
            labels.append(label_of[root])
        return labels
