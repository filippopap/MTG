"""Flask request validation for the JSON API (Pydantic schemas, no ASGI)."""
from functools import wraps
from inspect import signature, Parameter
from typing import get_type_hints, get_origin, Annotated
from flask import request, Request, jsonify
from pydantic import BaseModel, TypeAdapter, Field, ValidationError
from werkzeug.exceptions import HTTPException as WerkzeugHTTPException

class HTTPException(WerkzeugHTTPException):
    def __init__(self,status,detail):
        super().__init__(description=detail);self.code=status

class Query:
    def __init__(self,default=...,**constraints):
        self.default=default;self.constraints=constraints

def register(app,method,path,status=200):
    """Register a native Flask view; validate path, repeated query and JSON body."""
    import re
    def decorate(func):
        hints=get_type_hints(func);params=signature(func).parameters
        route=re.sub(r'\{(\w+)\}',lambda m:"<"+("int:" if hints.get(m[1]) is int else "")+m[1]+">",path)
        @wraps(func)
        def view(**path_args):
            args={}
            try:
                for name,p in params.items():
                    kind=hints.get(name,str);default=p.default
                    if kind is Request:args[name]=request;continue
                    if isinstance(kind,type) and issubclass(kind,BaseModel):
                        args[name]=kind.model_validate(request.get_json(silent=True));continue
                    if name in path_args:raw=path_args[name]
                    elif name in request.args:raw=request.args.getlist(name) if get_origin(kind) is list else request.args[name]
                    else:
                        raw=default.default if isinstance(default,Query) else default
                        if raw is ... or raw is Parameter.empty:raise ValueError("Parametro obbligatorio")
                    if isinstance(default,Query):kind=Annotated[kind,Field(**default.constraints)]
                    args[name]=TypeAdapter(kind).validate_python(raw)
            except (ValidationError,ValueError,TypeError):
                return jsonify(detail="Dati della richiesta non validi."),422
            result=func(**args)
            if isinstance(result,(dict,list)):
                from core.card_tags import annotate,overrides_for
                db=app.extensions.get("studio_db")
                annotate(result,overrides_for(db,result) if db else None)
                return jsonify(result),status
            return result
        app.add_url_rule(route,endpoint=func.__name__,view_func=view,methods=[method])
        return func
    return decorate
