from django import forms

from .cart import MAX_QTY


class AddToCartForm(forms.Form):
    sku = forms.CharField(max_length=20)
    quantity = forms.IntegerField(min_value=1, max_value=MAX_QTY, initial=1,
                                  error_messages={"min_value": f"Enter a whole number from 1 to {MAX_QTY}.",
                                                  "max_value": f"Enter a whole number from 1 to {MAX_QTY}."})
