package com.bozidar.tms.task_service.event;

import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

@Component
@Profile("!dapr")
public class RabbitTaskEventPublisher implements TaskEventPublisher {

    private final RabbitTemplate rabbitTemplate;
    private final String exchange;

    public RabbitTaskEventPublisher(RabbitTemplate rabbitTemplate,
                                    @Value("${app.rabbitmq.exchanges.task-events}") String exchange) {
        this.rabbitTemplate = rabbitTemplate;
        this.exchange = exchange;
    }

    @Override
    public void publish(TaskEvent event) {
        rabbitTemplate.convertAndSend(exchange, "", event);
    }
}
