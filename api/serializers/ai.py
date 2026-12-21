from rest_framework import serializers
from ai_assistant.models import Conversation, Message, LessonPlan


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = '__all__'

    def validate_conversation(self, conversation):
        request = self.context.get('request')
        if request and getattr(request, 'user', None) and conversation.user_id != request.user.id:
            raise serializers.ValidationError('You can only post to your own conversations.')
        return conversation


class ConversationSerializer(serializers.ModelSerializer):
    messages = MessageSerializer(many=True, read_only=True)
    user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Conversation
        fields = '__all__'


class LessonPlanSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(source='teacher.full_name', read_only=True)
    teacher = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = LessonPlan
        fields = '__all__'
