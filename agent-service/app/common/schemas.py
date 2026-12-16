from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    # from_attributes=True：允许从普通类对象读属性，完成类型转换
    # 要求属性名一致
    # 使用 model_validate() 转换
    model_config = ConfigDict(from_attributes=True)


class ListResponse[T](BaseSchema):
    """带 items 字段的列表响应"""

    items: list[T]


class PageResult[T](ListResponse[T]):
    """通用分页结果"""

    page: int
    page_size: int
    total: int
