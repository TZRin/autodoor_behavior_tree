/*
本代码由Knight20编写，用于单片机给CH9329模块发送数据，代码已经实际测试正常
如你测试有问题，请检查你的硬件是否正常以及通信波特率是否正常
代码基于STC12C5A60S2芯片，晶振11.0592M编写
接线说明：
单片机      CH9329
 GND		  GND
 P3.0		  TXD
 P3.1		  RXD
 VCC可以不接
*/
#include "reg52.h"	
#include <intrins.h>

sfr AUXR   = 0x8E;
sbit KEY1=P1^0;
sbit KEY2=P1^1;
sbit KEY3=P1^2;
#define uchar unsigned char
#define uint  unsigned int

void send_byte(unsigned char byte);
void delay(uint ms);
uchar key_dat[14]={0x57,0xAB,0x00,0x02,0x08,0,0,0,0,0,0,0,0,0};
uchar media_key[10]={0x57,0xAB,0x00,0x03,0x04,0x02,0,0,0,0};
uchar jd_mouse[13]={0x57,0xAB,0x00,0x04,0x07,0x02,0,0,0,0,0,0,0};
/*******************************************************************************
* 函数名         :UsartInit()
* 函数功能		   :设置串口
* 输入           : 无
* 输出         	 : 无
晶振：12M（89C52系列51单片机用12M晶振不支持9600波特率）
本代码基于STC12C5A60S2单片机编写，不可直接用于STC89C52系列
波特率：9600
*******************************************************************************/
void UsartInit()
{
	AUXR = AUXR|0x40;  // T1, 1T Mode
    TMOD = 0x20;
    SCON = 0x50;
    TH1 = 0xB8;
    TL1 = TH1;
    PCON = 0x80;
    EA = 1;
    ES = 1;
    TR1 = 1;
}

/*******************************************************************************
* 函 数 名       : main
* 函数功能		 : 主函数
* 输    入       : 无
* 输    出    	 : 无
*******************************************************************************/
void main()
{	
	uchar i=0;
	uint sum=0;
	UsartInit();  //	串口初始化
	while(1)
	{
		if(KEY1==0)//普通按键示例
		{
			delay(10);
			if(KEY1==0)
			{
				//key_dat[5]=0x02;//同时按下shift
				key_dat[7]=0x04;//载入按键a的键值
				
				sum=0;
				for(i=0;i<13;i++)//计算校验和
				{
					sum=sum+key_dat[i];
				}
				key_dat[13]=sum%256;
				for(i=0;i<14;i++)//发送指令
				{
					send_byte(key_dat[i]);
				}
			
				while(!KEY1);//等待按键松开
				//key_dat[5]=0;//松开shift
				key_dat[7]=0;//松开按键
				sum=0;
				for(i=0;i<13;i++)//计算校验和
				{
					sum=sum+key_dat[i];
				}
				key_dat[13]=sum%256;
				for(i=0;i<14;i++)//发送指令
				{
					send_byte(key_dat[i]);
				}
			}
		}
		else if(KEY2==0)//多媒体按键示例
		{
			delay(10);
			if(KEY2==0)
			{
				media_key[6]=0x04;//载入静音按键键值
				sum=0;
				for(i=0;i<8;i++)//计算校验和
				{
					sum=sum+media_key[i];
				}
				media_key[9]=sum%256;
				for(i=0;i<10;i++)//发送指令
				{
					send_byte(media_key[i]);
				}
			
				while(!KEY2);//等待按键松开
				media_key[6]=0;//松开按键
				sum=0;
				for(i=0;i<8;i++)//计算校验和
				{
					sum=sum+media_key[i];
				}
				media_key[9]=sum%256;
				for(i=0;i<10;i++)//发送指令
				{
					send_byte(media_key[i]);
				}
			}
		}
		else if(KEY3==0)//绝对鼠标示例
		{
			delay(10);
			if(KEY3==0)
			{
				jd_mouse[6]=0x01;//鼠标左键按下
				sum=0;
				for(i=0;i<11;i++)//计算校验和
				{
					sum=sum+jd_mouse[i];
				}
				jd_mouse[12]=sum%256;
				for(i=0;i<13;i++)//发送指令
				{
					send_byte(jd_mouse[i]);
				}
			
				while(!KEY3);//等待按键松开
				jd_mouse[6]=0;//松开按键
				sum=0;
				for(i=0;i<11;i++)//计算校验和
				{
					sum=sum+jd_mouse[i];
				}
				jd_mouse[12]=sum%256;
				for(i=0;i<13;i++)//发送指令
				{
					send_byte(jd_mouse[i]);
				}
			}
		}

	}		
}

void send_byte(unsigned char byte)
{
	SBUF=byte;//将接收到的数据放入到发送寄存器
	while(!TI);			 //等待发送数据完成
	TI=0;						 //清除发送完成标志位
}
void delay(uint ms)
{       // 延时子程序
	 uchar a,b ;
	 while(ms--)
	 {
	  	for(b=35;b>0;b--)
			for(a=1;a>0;a--);
	 }
}
/*******************************************************************************
* 函数名         : Usart() interrupt 4
* 函数功能		  : 串口通信中断函数
* 输入           : 无
* 输出         	 : 无
*******************************************************************************/
void UARTInterrupt(void) interrupt 4
{
    if(RI)
    {
        RI = 0;
        //add your code here!
    }
    else
        TI = 0;
}

