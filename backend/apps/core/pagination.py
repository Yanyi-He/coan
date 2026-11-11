from rest_framework.pagination import CursorPagination, PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class CreatedCursorPagination(CursorPagination):
    """Stable infinite-scroll pagination for append-heavy feeds."""

    page_size = 30
    ordering = "-created_at"
    page_size_query_param = "page_size"
    max_page_size = 100
