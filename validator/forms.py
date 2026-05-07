from django import forms


class ATPValidationForm(forms.Form):
    sample = forms.CharField(
        label='ATP Sample',
        max_length=200,
        widget=forms.TextInput(attrs={'placeholder': 'Enter ATP value to validate'}),
        help_text='Enter the ATP value to validate.',
    )
