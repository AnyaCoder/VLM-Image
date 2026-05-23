class PipelineError(RuntimeError):
    pass


class SearchResultError(PipelineError):
    pass


class PageContextError(PipelineError):
    pass


class ImageDownloadError(PipelineError):
    pass


class LabelResponseError(PipelineError):
    pass
